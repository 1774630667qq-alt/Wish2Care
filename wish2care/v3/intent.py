"""Compile Chinese or already structured wishes into a closed, offline care graph."""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, fields
import json
import math
import os
import re
from typing import Literal
from unicodedata import normalize

from ..providers.base import ModelProvider, ProviderRequest
from ..providers.openai_compatible import OpenAICompatibleProvider
from .benchmarks import BENCHMARK_TEXTS


@dataclass(frozen=True, slots=True)
class FunctionalRequirement:
    req_id: str
    zone: str
    capability: str
    response_zone: str
    confirmation: str


@dataclass(frozen=True, slots=True)
class CareIntentContract:
    zones: tuple[str, ...] = ()
    requirements: tuple[FunctionalRequirement, ...] = ()
    budget_rmb_max: int | float = 800
    order_quantity: int = 10
    battery_autonomy_days_min: int = 0
    prefer_wireless: bool = False
    allow_wired_rs485: bool = True
    blackout_guide_required: bool = False
    redundant_links_required: bool = False
    passive_buzzer_required: bool = False
    adc1_channels_min: int = 0
    camera: Literal["forbidden"] = "forbidden"
    status: Literal["ok", "blocked", "unrecognized_requirement"] = "ok"
    reason: str = ""

    @property
    def exit_code(self) -> int:
        return 0 if self.status == "ok" else 2

    def to_dict(self) -> dict:
        result = asdict(self)
        result["zones"] = list(self.zones)
        result["requirements"] = list(result["requirements"])
        result["exit_code"] = self.exit_code
        return result


_ZONES = {
    "bedside": "床头|床边|卧室|床旁",
    "bathroom": "卫生间|洗手间|浴室|卫浴|厕所|盥洗室",
    "kitchen": "厨房|灶间",
    "hallway": "走廊|过道|楼道",
    "entryway": "入户|玄关|门口",
    "whole_home": "全屋|全家|全宅|中枢",
}
_CAPABILITIES = {
    "night_light": "柔光夜灯|小夜灯|夜灯|柔光灯|夜间照明|起夜照明",
    "supervised_loop": "拉绳(?:监督回路|回路|呼救|求助)?|监督回路|防断线回路|eolr",
    "environment": "温湿度?|露点|温度|湿度",
    "water_leak": "漏水|水浸|浸水|积水|渗水|漏液",
    "door_contact": "门磁|门开关|开关门|门状态",
    "radar_presence": "毫米波(?:雷达)?|雷达|晕厥|晕倒|昏倒|昏厥|人体存在|存在感知|久留不动",
    "appliance_ct": "电器(?:负载|用电|电流)?(?:监测|检测|ct)?|用电监测|负载监测|电流互感器|ct",
    "away_confirmation": "离家确认|离家检测|离家感知",
    "alert": "(?:有源|无源)?蜂鸣器?|指示灯|声光|声音报警|本地报警|本地告警",
    "vibration": "振动|震动|振子",
    "human_ack": "一键确认|按钮确认|按键确认|人工确认|确认按键|确认按钮|确认|ack",
}
_ACTUATOR = re.compile(
    r"(?:燃气|煤气|天然气)(?:总|电磁)?阀|市电(?:开关|插座|继电器|控制)|(?:220|230)(?:v|伏)|高压继电器|"
    r"门锁|开锁|反锁|自动(?:给药|喂药|投药|配药|注射)|注射器|"
    r"gas[_ -]?valve|mains[_ -]?switch|door[_ -]?lock|medical[_ -]?dosing|automatic[_ -]?dosing"
)
_NEGATION = r"不要|不需要|不允许|不用|别用|不接|不装|不走|不使用|禁止|禁用|拒绝|无需|去掉|删除|取消|移除|删掉"
_CAMERA = r"摄像头|摄像机|摄像|录像|视频监控|视频|camera"
_WIRED = r"(?:有线)?rs-?485(?:总线)?|有线(?:总线|连接|通信|布线|网络)?|布线|拉线|走线|总线"


def _vocabulary(words: dict[str, str]) -> str:
    return "|".join(f"(?P<{key}>{key}|{pattern})" for key, pattern in words.items())


# Match at every position. An unconsumed physical request, even in a sentence
# with several recognized features, invalidates the whole graph.
_TOKEN = re.compile("|".join((
    rf"(?P<no_camera>(?:{_NEGATION}|无)(?:安装|使用)?(?:{_CAMERA}))",
    rf"(?P<no_wire>(?:{_NEGATION}|无)(?:使用|接入|走)?(?:{_WIRED}))",
    r"(?P<redundant>(?:有线[/和与+]?无线|无线[/和与+]?有线)(?:双链路|双)?冗余|双冗余)",
    r"(?P<wireless_only>纯(?:esp-?now|无线)|仅(?:用|使用)?无线|只(?:用|使用|走)?无线)",
    r"(?P<wireless>无线|esp-?now)",
    rf"(?P<wired>{_WIRED})",
    r"(?P<budget>(?:预算(?:上限|最多|不超过|不高于|为|为限)?[:=]?|单价|不超过|最多|<=|≤)"
    r"(?:<=|≤)?(?:¥|人民币)?\d+(?:\.\d{1,2})?(?:元|块钱|rmb)?|¥\d+(?:\.\d{1,2})?)",
    r"(?P<quantity>(?:订单数量|批量|数量|订购|下单|采购|订货)[:为=]?\d+(?:套|件|台|块)?)",
    r"(?P<autonomy>(?:电池)?续航(?:时间)?(?:至少|不少于|不低于|达到|>=|≥|为|:)?\d+[天日])",
    r"(?P<adc>\d+路adc1(?:模拟)?(?:通道)?)",
    r"(?P<blackout>(?:停电|断电|掉电)(?:时)?(?:逃生|应急)?(?:引导|指引|照明|导引|亮灯|照明灯|导向)(?:灯|照明)?)",
    r"(?P<ways>第二路|第2路|双路|两路|[1-9]\d{0,2}路)",
    rf"(?P<remove>{_NEGATION})",
    r"(?P<target>发送到|发送至|传送到|传送至|传递到|传到|传至|传给|上报至|上报到|推送到|通知到|通知|传|发给|发到|送到|报到|提醒到|报警到|告警到)",
    _vocabulary(_ZONES), _vocabulary(_CAPABILITIES),
    r"(?P<skip>[,、。;:!?.()【】/+，]|需要|希望|想要|帮我|请|给我|做一个|做个|做|设计|支持|要求|新增|再加|增加|添加|"
    r"加上|加|独立|同时|另外|还要|并且|以及|和|与|及|并|的|在|为|有|带|用|从|通过|经由|经|采用|使用|优先|方式|"
    r"组网|通信|通讯|连接|链路|跨房|单板|本地|监测|检测|感知|监控|预防|防止|防|发生|时|后|将|把|情况|消息|信号|"
    r"报警|告警|提醒|接收|响应|节点|伴侣|哨兵|模块|功能|usb-?c|电池后备|后备电池|电池备份|电池供电|供电|备电)"
)))


def _unknown(reason: str) -> CareIntentContract:
    return CareIntentContract(status="unrecognized_requirement", reason=reason)


def _blocked(reason: str) -> CareIntentContract:
    return CareIntentContract(status="blocked", reason=reason)


def _clean(text: str) -> str:
    return re.sub(r"\s+", "", normalize("NFKC", text).lower())


def _offline(text: str) -> dict | CareIntentContract:
    text = _clean(text)
    if _ACTUATOR.search(text):
        return _blocked("unsafe_actuator")
    # A negative elsewhere in the sentence cannot waive a camera request.
    if re.search(_CAMERA, re.sub(rf"(?:{_NEGATION}|无)(?:安装|使用)?(?:{_CAMERA})", "", text)):
        return _blocked("privacy_camera")

    options = {}
    counts = Counter()
    # An explicit destination closes the preceding group of sensor requests.
    # Keep it separate from a receiver declared up front (e.g. 床头接收…).
    pending = set()
    destinations = {}
    zone = receiver = None
    removing = directing = False
    ways = None
    position = 0
    while position < len(text):
        token = _TOKEN.match(text, position)
        if token is None:
            return _unknown("unsupported_text")
        position = token.end()
        key = token.lastgroup
        value = token.group()
        if key in _ZONES:
            zone = key
            if directing:
                for pair in pending:
                    destinations[pair] = zone
                pending.clear()
                directing = False
            elif text.startswith("接收", position):
                receiver = zone
        elif key in _CAPABILITIES:
            source = zone or _default_zone(key)
            if (removing or ways) and (source, key) not in counts:
                existing = [z for z, cap in counts if cap == key]
                if len(existing) == 1:
                    source = existing[0]
            pair = source, key
            if removing:
                counts[pair] = max(0, counts[pair] - (1 if ways else counts[pair]))
                if not counts[pair]:
                    pending.discard(pair)
                    destinations.pop(pair, None)
            else:
                counts[pair] = max(counts[pair], ways or 1)
                if key not in {"alert", "vibration", "human_ack", "night_light"}:
                    pending.add(pair)
            if key == "alert" and value.startswith("无源"):
                options["passive_buzzer_required"] = not removing
            removing = False
            ways = None
        elif key in {"budget", "quantity", "autonomy", "adc"}:
            number = re.search(r"\d+(?:\.\d+)?", value).group()
            name = {"budget": "budget_rmb_max", "quantity": "order_quantity",
                    "autonomy": "battery_autonomy_days_min", "adc": "adc1_channels_min"}[key]
            amount = float(number) if "." in number else int(number)
            if name in options and options[name] != amount:
                return _unknown(name)
            options[name] = amount
        elif key in {"wireless", "wireless_only", "no_wire"}:
            options["prefer_wireless"] = True
            if key != "wireless":
                options["allow_wired_rs485"] = False
        elif key == "redundant":
            options["redundant_links_required"] = True
        elif key == "blackout":
            options["blackout_guide_required"] = not removing
            removing = False
        elif key == "remove":
            removing = True
        elif key == "target":
            directing = True
        elif key == "ways":
            ways = int(value[:-1]) if value[0].isdigit() else 2
    if removing or directing or ways:
        return _unknown("incomplete_requirement")

    if counts["bedside", "alert"] or counts["bedside", "human_ack"]:
        receiver = receiver or "bedside"
    if receiver:
        for pair in pending:
            destinations[pair] = receiver
    rows = []
    for (source, capability), count in sorted(counts.items()):
        response = destinations.get((source, capability), source)
        for index in range(1, count + 1):
            rows.append({"req_id": f"{source}-{capability}-{index}", "zone": source,
                         "capability": capability, "response_zone": response,
                         "confirmation": "button" if counts[response, "human_ack"] else "none"})
    if not rows and options.get("adc1_channels_min"):
        options["zones"] = [zone or "bedside"]
    return {"requirements": rows, **options}


def _default_zone(capability: str) -> str:
    if capability in {"environment", "water_leak", "door_contact", "radar_presence"}:
        return "bathroom"
    if capability == "appliance_ct":
        return "whole_home"
    if capability == "away_confirmation":
        return "entryway"
    return "bedside"


_OPTION_NAMES = {field.name for field in fields(CareIntentContract)} - {"zones", "requirements", "status", "reason"}
_REQUEST_KEYS = {field.name for field in fields(FunctionalRequirement)}


def _structured(data: dict) -> CareIntentContract:
    constraints = data.get("constraints", {})
    if not isinstance(constraints, dict):
        return _unknown("constraints")
    for layer in (data, constraints):
        camera = layer.get("camera", "forbidden")
        if camera != "forbidden" and camera is not False:
            return _blocked("privacy_camera")
    if data.get("status") == "blocked":
        reason = data.get("reason")
        return _blocked(reason if reason in ("unsafe_actuator", "privacy_camera") else "blocked_input")
    rows = data.get("requirements")
    if not isinstance(rows, (list, tuple)):
        return _unknown("requirements")
    for row in rows:
        if isinstance(row, dict) and isinstance(row.get("capability"), str):
            capability = _clean(row["capability"])
            if _ACTUATOR.search(capability):
                return _blocked("unsafe_actuator")
            if re.search(_CAMERA, capability):
                return _blocked("privacy_camera")
    if data.get("status", "ok") != "ok" or data.get("exit_code", 0) != 0 or data.get("reason"):
        return _unknown("invalid_input_status")
    if data.keys() - _OPTION_NAMES - {"requirements", "zones", "constraints", "status", "reason", "exit_code"}:
        return _unknown("unsupported_field")
    if constraints.keys() - _OPTION_NAMES or constraints.keys() & data.keys():
        return _unknown("constraints")
    options = {**constraints, **{key: data[key] for key in _OPTION_NAMES & data.keys()}}
    options["camera"] = "forbidden"
    for key, value in options.items():
        if key == "budget_rmb_max":
            if type(value) not in {int, float} or value < 0 or (isinstance(value, float) and not math.isfinite(value)):
                return _unknown(key)
        elif key in {"order_quantity", "battery_autonomy_days_min", "adc1_channels_min"}:
            if type(value) is not int or value < (1 if key == "order_quantity" else 0):
                return _unknown(key)
        elif key != "camera" and type(value) is not bool:
            return _unknown(key)
    if options.get("redundant_links_required") and not options.get("allow_wired_rs485", True):
        return _unknown("conflicting_links")

    requirements = []
    zones = set()
    ids = set()
    for row in rows:
        if not isinstance(row, dict) or row.keys() - _REQUEST_KEYS or not all(isinstance(v, str) and v.strip() for v in row.values()):
            return _unknown("requirement")
        source, capability = row.get("zone"), row.get("capability")
        response = row.get("response_zone", source)
        confirmation = row.get("confirmation", "none")
        if source not in _ZONES or response not in _ZONES or capability not in _CAPABILITIES:
            return _unknown("unsupported_requirement")
        if confirmation not in {"none", "button", "manual", "human_ack"}:
            return _unknown("confirmation")
        req_id = row.get("req_id", f"REQ-{len(ids) + 1:03d}")
        if req_id in ids:
            return _unknown("duplicate_req_id")
        ids.add(req_id)
        zones.update((source, response))
        requirements.append(FunctionalRequirement(req_id, source, capability, response, confirmation))
    if not requirements:
        declared = data.get("zones")
        if not options.get("adc1_channels_min") or not isinstance(declared, (list, tuple)) or len(declared) != 1:
            return _unknown("requirements")
        if not isinstance(declared[0], str) or declared[0] not in _ZONES:
            return _unknown("zones")
        zones.add(declared[0])
    if "zones" in data:
        declared = data["zones"]
        if not isinstance(declared, (list, tuple)) or not all(isinstance(z, str) for z in declared) or set(declared) != zones:
            return _unknown("zones")
    return CareIntentContract(tuple(sorted(zones)), tuple(requirements), **options)


def _model_intent(text: str, guarded: CareIntentContract, provider: ModelProvider | None) -> CareIntentContract:
    if os.getenv("WISH2CARE_ENABLE_NETWORK_MODE", "0").lower() not in {"1", "true", "yes", "on"}:
        raise RuntimeError("LLM mode requires WISH2CARE_ENABLE_NETWORK_MODE=1")
    if provider is None:
        provider = OpenAICompatibleProvider(role="requirement_agent")
    response = provider.complete(ProviderRequest(
        role="requirement_agent",
        task=("将中文需求编译为单个 JSON 对象。禁止增删需求或执行动作。zones 为区域数组，requirements 为对象数组，"
              "每项含唯一 req_id、zone、capability、response_zone、confirmation (none/button)。"
              f"区域限 {', '.join(_ZONES)}。能力限 {', '.join(_CAPABILITIES)}。"
              f"顶层约束为 {', '.join(sorted(_OPTION_NAMES))}。camera 必须为 forbidden。"
              "未声明的约束可省略。无法表达的需求返回 status=unrecognized_requirement。"),
        input={"text": text},
    ))
    try:
        content = response.output["choices"][0]["message"]["content"]
        if not isinstance(content, str):
            return _unknown("invalid_model_output")
        proposal = json.loads(content.strip().removeprefix("```json").removeprefix("```").removesuffix("```"))
    except (KeyError, IndexError, TypeError, json.JSONDecodeError):
        return _unknown("invalid_model_output")
    if not isinstance(proposal, dict):
        return _unknown("invalid_model_output")
    candidate = _structured(proposal)
    if candidate.status == "ok" and equivalent_summary(candidate) != equivalent_summary(guarded):
        return _unknown("model_intent_mismatch")
    return candidate


def compile_intent(text: str | dict, mode: str = "offline", *, provider: ModelProvider | None = None) -> CareIntentContract:
    """Validate local input first. Only explicit, enabled llm mode may send recognized text."""
    if mode not in {"offline", "structured", "llm"} or (mode == "structured" and not isinstance(text, dict)):
        raise ValueError("expected offline, structured or llm mode")
    if isinstance(text, dict):
        return _structured(text)
    if not isinstance(text, str):
        return _unknown("input_type")
    proposal = _offline(text)
    if isinstance(proposal, CareIntentContract):
        return proposal
    guarded = _structured(proposal)
    if mode == "llm" and guarded.status == "ok":
        return _model_intent(text, guarded, provider)
    return guarded


def equivalent_summary(intent: CareIntentContract | str | dict) -> dict:
    """Compare semantic edges including multiplicity, independent of source order and IDs."""
    if not isinstance(intent, CareIntentContract):
        intent = compile_intent(intent)
    summary = intent.to_dict()
    for row in summary["requirements"]:
        del row["req_id"]
    summary["requirements"].sort(key=lambda row: (row["zone"], row["capability"], row["response_zone"], row["confirmation"]))
    return summary


def intent_qualification() -> dict:
    original = compile_intent("卫生间漏水防晕倒无线传床头，不要有线总线")
    paraphrase = compile_intent("浴室防昏厥和水浸，通过无线发送到床边，禁用RS-485")
    samples = {name: compile_intent(text) for name, text in BENCHMARK_TEXTS.items()}
    added = compile_intent(BENCHMARK_TEXTS["T1"] + "，新增第二路拉绳")
    removed = compile_intent(BENCHMARK_TEXTS["T2"] + "，删掉振动提醒")
    checks = {
        "synonyms": original.status == "ok" and equivalent_summary(original) == equivalent_summary(paraphrase),
        "structured": all(item.status == "ok" and compile_intent(item.to_dict()) == item for item in samples.values()),
        "added_loop": Counter(r.capability for r in added.requirements) == Counter(r.capability for r in samples["T1"].requirements) + Counter(supervised_loop=1),
        "removed_vibration": Counter(r.capability for r in removed.requirements) + Counter(vibration=1) == Counter(r.capability for r in samples["T2"].requirements),
        "blocked": all(compile_intent(text).status == "blocked" for text in ("床头摄像头", "打开燃气阀", "市电开关", "门锁", "自动给药")),
        "unknown": compile_intent("床头夜灯和血氧检测").status == "unrecognized_requirement",
    }
    return {"status": "PASS" if all(checks.values()) else "FAIL", "checks": checks,
            "summary": equivalent_summary(original)}
