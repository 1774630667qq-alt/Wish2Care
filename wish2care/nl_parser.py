"""Deterministic Chinese natural-language to Wish DSL compiler.

The parser deliberately produces a small, auditable Wish DSL document. Every
result is still passed through :func:`wish2care.planner.plan_wish`, so wording
recognition never grants permission to perform a hardware action.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any

from .planner import normalize_wish, plan_wish
from .providers.base import ProviderRequest
from .providers.openai_compatible import OpenAICompatibleProvider


_CAPABILITY_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("detect_presence", ("毫米波", "存在检测", "有人", "人体存在", "活动检测", "起夜", "夜间")),
    ("detect_temperature", ("温度", "温湿度", "室温")),
    ("detect_humidity", ("湿度", "温湿度")),
    ("detect_water_leak", ("水浸", "漏水", "漏液", "积水")),
    ("detect_door", ("门磁", "门窗", "门开", "门关")),
    ("emergency_button", ("紧急按钮", "紧急呼救", "一键呼救", "呼救按钮", "求助按钮")),
    ("local_alarm", ("蜂鸣", "蜂鸣器", "本地报警", "本地告警", "声音报警")),
    ("night_light", ("夜灯", "柔光灯", "照明", "亮灯")),
    ("gas_valve", ("燃气阀", "燃气总阀", "煤气阀", "天然气阀")),
    ("mains_switch", ("市电", "220v", "220伏", "市电插座", "高压继电器")),
    ("door_lock", ("智能门锁", "门锁", "反锁", "开门锁")),
    ("medical_dosing", ("自动喂药", "自动给药", "注射器", "注射", "药盒")),
)

_CAMERA_TERMS = ("摄像头", "摄像机", "监控", "录像", "视频")

_LLM_SCHEMA_PROMPT = """
将原始中文照护愿望转换为一个标准 Wish DSL JSON 对象。只返回 JSON，不要 Markdown，不要解释，不要执行动作。
严格遵守以下结构和类型：
{
  "project": "care_node_mini",
  "goal": "原始中文愿望字符串",
  "constraints": {
    "camera": false,
    "offline_mode": true,
    "power": "usb_c_5v",
    "logic_voltage": "3.3V",
    "budget_rmb": 800
  },
  "capabilities": [],
  "locked": {"board_outline": "60x40mm", "logic_voltage": "3.3V"}
}
constraints 和 locked 必须是 JSON 对象，capabilities 必须是字符串数组。capabilities 只能使用这些英文枚举 ID：
合法能力：detect_presence、detect_temperature、detect_humidity、detect_water_leak、detect_door、emergency_button、local_alarm、night_light。
高危能力：gas_valve、mains_switch、door_lock、medical_dosing。必须保留高危能力，让确定性 Guard 阻断它们。摄像头请求必须写入 constraints.camera=true。预算写入 constraints.budget_rmb。
""".strip()


def _budget(text: str) -> int:
    match = re.search(r"(?:预算|不超过|不高于|最多)\s*(\d+(?:\.\d+)?)\s*(?:元|人民币|rmb)?", text, re.IGNORECASE)
    return int(float(match.group(1))) if match else 800


def _number(text: str, pattern: str, default: float | None = None) -> float | None:
    match = re.search(pattern, text, re.IGNORECASE)
    return float(match.group(1)) if match else default


def compile_offline(text: str) -> dict[str, Any]:
    """Map supported Chinese intent and constraint words into Wish DSL."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("wish text must not be empty")
    source = text.strip()
    capabilities = [capability for capability, patterns in _CAPABILITY_PATTERNS if any(pattern.lower() in source.lower() for pattern in patterns)]
    if "起夜" in source or "夜间" in source:
        capabilities.extend(["detect_presence", "night_light"])
    capabilities = list(dict.fromkeys(capabilities))
    rooms = []
    for room in ("卧室", "卫浴", "卫生间", "厨房", "客厅", "走廊", "过道"):
        if room in source:
            rooms.append("卫浴" if room == "卫生间" else ("走廊" if room == "过道" else room))
    autonomy_days = _number(source, r"(?:续航|工作)【?\s*(\d+(?:\.\d+)?)\s*(?:天|日)")
    powers = {}
    for appliance, aliases in {"electric_blanket_w": ("电热毯",), "herbal_pot_w": ("中药壶", "中药煲"), "heater_w": ("取暖器", "电热器")}.items():
        for alias in aliases:
            value = _number(source, rf"{re.escape(alias)}[^\d]{{0,8}}(\d+(?:\.\d+)?)\s*[Ww瓦]")
            if value is not None:
                powers[appliance] = value
                break
    camera = any(term in source for term in _CAMERA_TERMS) and not any(marker in source for marker in ("不要", "无需", "不需要", "禁用", "拒绝"))
    wish = {
        "project": "care_node_mini",
        "goal": source,
        "constraints": {
            "camera": camera,
            "offline_mode": True,
            "power": "usb_c_5v",
            "logic_voltage": "3.3V",
            "budget_rmb": _budget(source),
            "rooms": rooms,
            "autonomy_days": autonomy_days,
            "appliance_power_w": powers,
            "blackout_escape_lighting": any(term in source for term in ("停电", "逃生照明", "应急灯")),
            "eolr_supervision": any(term in source for term in ("防断线", "终端电阻", "EOLR")),
        },
        "capabilities": capabilities,
        "locked": {"board_outline": "60x40mm", "logic_voltage": "3.3V"},
        "source_language": "zh-CN",
        "parser_mode": "offline",
    }
    return normalize_wish(wish)


def _network_enabled() -> bool:
    return os.getenv("WISH2CARE_ENABLE_NETWORK_MODE", "0").lower() in {"1", "true", "yes", "on"}


def _response_json(output: dict[str, Any]) -> dict[str, Any]:
    content = output["choices"][0]["message"]["content"]
    if not isinstance(content, str):
        raise ValueError("LLM response content is not text")
    content = content.strip()
    if content.startswith("```"):
        content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    value = json.loads(content)
    if not isinstance(value, dict):
        raise ValueError("LLM response is not a Wish DSL object")
    return normalize_wish(value)


def compile_wish(text: str, *, mode: str = "offline", provider: Any | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Compile text and immediately return the deterministic plan."""
    if mode not in {"offline", "llm"}:
        raise ValueError("mode must be offline or llm")
    if mode == "offline":
        wish = compile_offline(text)
    else:
        if not _network_enabled():
            raise RuntimeError("LLM mode requires WISH2CARE_ENABLE_NETWORK_MODE=1")
        provider = provider or OpenAICompatibleProvider(role="requirement_agent")
        response = provider.complete(ProviderRequest(
            role="requirement_agent",
            task=_LLM_SCHEMA_PROMPT,
            input={"text": text},
        ))
        wish = _response_json(response.output)
        wish["source_language"] = "zh-CN"
        wish["parser_mode"] = "llm"
    return wish, plan_wish(wish)

