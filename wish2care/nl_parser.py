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


def _budget(text: str) -> int:
    match = re.search(r"(?:预算|不超过|不高于|最多)\s*(\d+(?:\.\d+)?)\s*(?:元|人民币|rmb)?", text, re.IGNORECASE)
    return int(float(match.group(1))) if match else 800


def compile_offline(text: str) -> dict[str, Any]:
    """Map supported Chinese intent and constraint words into Wish DSL."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("wish text must not be empty")
    source = text.strip()
    capabilities = [capability for capability, patterns in _CAPABILITY_PATTERNS if any(pattern.lower() in source.lower() for pattern in patterns)]
    if "起夜" in source or "夜间" in source:
        capabilities.extend(["detect_presence", "night_light"])
    capabilities = list(dict.fromkeys(capabilities))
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
            task=("将中文照护愿望转换为标准 Wish DSL JSON。只返回 JSON 对象，保留所有安全相关请求，" 
                  "不要执行动作，不要绕过确定性 Guard。字段必须包含 project、goal、constraints、capabilities、locked。"),
            input={"text": text},
        ))
        wish = _response_json(response.output)
        wish["source_language"] = "zh-CN"
        wish["parser_mode"] = "llm"
    return wish, plan_wish(wish)

