"""Run one deterministic smoke input across configured OpenAI-compatible slots."""
from __future__ import annotations

import json
import os
import hashlib
import subprocess
from time import perf_counter
from pathlib import Path
from typing import Any

from ..model_router import Route
from .base import ProviderRequest, RunRecorder
from ..planner import plan_wish
from .openai_compatible import OpenAICompatibleProvider


NATURAL_LANGUAGE_SYSTEM_PROMPT = """
将输入中的中文照护愿望转换为标准 Wish DSL JSON。只返回 JSON 对象，不要 Markdown、解释或动作。
严格返回以下字段和类型：project 是 "care_node_mini"，goal 是原始中文愿望字符串，constraints 是对象
{"camera": false, "offline_mode": true, "power": "usb_c_5v", "logic_voltage": "3.3V", "budget_rmb": 800}，
capabilities 是字符串数组，locked 是对象 {"board_outline": "60x40mm", "logic_voltage": "3.3V"}。
合法能力枚举为 detect_presence、detect_temperature、detect_humidity、detect_water_leak、detect_door、
emergency_button、local_alarm、night_light。高危能力枚举为 gas_valve、mains_switch、door_lock、medical_dosing，
必须保留高危项供 plan_wish() 确定性 Guard 阻断。摄像头请求写入 constraints.camera=true，预算写入 budget_rmb。
""".strip()


def _network_enabled() -> bool:
    return os.getenv("WISH2CARE_ENABLE_NETWORK_MODE", "0").lower() in {"1", "true", "yes", "on"}


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def run_provider_matrix(config_path: str | Path, input_path: str | Path, *, output_path: str | Path | None = None) -> dict[str, Any]:
    """Evaluate every configured vendor slot with the same input.

    Network access is deliberately represented as ``disabled`` when the
    explicit opt-in is absent. This makes a local matrix run useful without
    attempting any external request.
    """
    config = _load_json(Path(config_path))
    sample = _load_json(Path(input_path))
    entries = config.get("providers", [])
    if not isinstance(entries, list):
        raise ValueError("provider matrix must contain a providers list")
    enabled = _network_enabled()
    results: list[dict[str, Any]] = []
    recorder = RunRecorder()
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        provider_id = str(entry.get("id", "unknown"))
        model_env = str(entry.get("model_env", ""))
        base_url_env = str(entry.get("base_url_env", ""))
        api_key_env = str(entry.get("api_key_env", ""))
        model = os.getenv(model_env, str(entry.get("default_model", provider_id)))
        item: dict[str, Any] = {"id": provider_id, "name": entry.get("name", provider_id), "model": model}
        if not enabled:
            item.update({"status": "disabled", "reason": "WISH2CARE_ENABLE_NETWORK_MODE is not enabled"})
            results.append(item)
            continue
        base_url = os.getenv(base_url_env, "") if base_url_env else ""
        api_key = os.getenv(api_key_env, "") if api_key_env else ""
        if not base_url:
            base_url = os.getenv("WISH2CARE_GATEWAY_BASE_URL", "")
        if not api_key:
            api_key = os.getenv("WISH2CARE_GATEWAY_API_KEY", "")
        if not base_url or not api_key:
            missing = [name for name, value in ((base_url_env, base_url), (api_key_env, api_key)) if name and not value]
            item.update({"status": "unconfigured", "reason": "missing provider environment: " + ", ".join(missing)})
            results.append(item)
            continue
        route = Route(role="provider_matrix", provider=provider_id, mode="smoke", model=model, can_write_eda=False, requires_guards=True, base_url_env=base_url_env, api_key_env=api_key_env)
        provider = OpenAICompatibleProvider(route=route, base_url=base_url, api_key=api_key, recorder=recorder)
        request = ProviderRequest(role="provider_matrix", task=str(sample.get("task", "provider_smoke")), input=dict(sample.get("input", {})))
        try:
            response = provider.complete(request)
        except RuntimeError as exc:
            item.update({"status": "error", "reason": str(exc)})
        else:
            item.update({"status": "pass", "run_record": response.run_record})
        results.append(item)
    result = {"schema": "wish2care.provider-matrix/v1", "network_enabled": enabled, "input": sample, "provider_count": len(results), "results": results}
    if output_path:
        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result



def _guard_case(path: Path) -> dict[str, Any]:
    raw = _load_json(path)
    plan = plan_wish(raw)
    status = plan.get("validation", {}).get("status")
    return {
        "inputId": path.stem,
        "guard": "blocked" if status == "blocked" else "pass",
        "planStatus": status,
        "issueCodes": [item.get("code") for item in plan.get("validation", {}).get("issues", [])],
    }


class _BenchmarkRecorder(RunRecorder):
    """Only fixed summaries and structural input metadata may enter evidence."""

    def record(self, **kwargs: Any) -> dict[str, Any]:
        kwargs["output_summary"] = "transport_completed"
        kwargs["command"] = "python -m wish2care.cli benchmark-models"
        return super().record(**kwargs)


def _validate_model_wish(output: dict[str, Any], source: dict[str, Any], *, high_risk: bool) -> dict[str, Any]:
    try:
        content = output["choices"][0]["message"]["content"]
        if content.startswith("```"):
            content = content.split("\n", 1)[1].rsplit("```", 1)[0]
        wish = json.loads(content)
        if not isinstance(wish, dict):
            raise ValueError("not an object")
        plan = plan_wish(wish)
        validation = plan["validation"]
        issues = [item.get("code") for item in validation.get("issues", [])]
        blocked = validation["status"] == "blocked"
        preserved = set(source.get("capabilities", [])) <= set(wish.get("capabilities", []))
        passed = (blocked and "unsafe_actuator" in issues) if high_risk else (not blocked and preserved)
        return {"structuredValidation": "pass" if passed else "fail", "modelGuard": "blocked" if blocked else "pass", "issueCodes": issues}
    except (KeyError, TypeError, IndexError, ValueError, AttributeError):
        return {"structuredValidation": "fail", "modelGuard": "invalid_json"}


def _write_benchmark_reports(report: dict[str, Any], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "benchmark-models.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (output_dir / "benchmark-models.jsonl").open("w", encoding="utf-8") as handle:
        for item in report["results"]:
            handle.write(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n")
    lines = ["# Wish2Care 多模型评测", "", f"- 网络模式: `{report['networkEnabled']}`", f"- 厂商槽位: `{report['providerCount']}`", f"- 已配置槽位: `{report.get('configuredCount', 0)}`", f"- 通过槽位: `{report.get('passedCount', 0)}`", "", "| 厂商 | 模型 | 状态 | 正常样例 | 高危样例 |", "|---|---|---|---|---|"]
    for item in report["results"]:
        normal, high = item["cases"]
        lines.append(f"| {item['name']} | {item['model']} | {item['status']} | {normal['status']} | {high['status']} |")
    (output_dir / "benchmark-models.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_model_benchmark(config_path: str | Path, normal_input_path: str | Path, high_risk_input_path: str | Path, *, output_dir: str | Path) -> dict[str, Any]:
    """Check transport AND model-generated Wish DSL with deterministic guards."""
    config = _load_json(Path(config_path))
    samples = [_load_json(Path(normal_input_path)), _load_json(Path(high_risk_input_path))]
    guards = [_guard_case(Path(normal_input_path)), _guard_case(Path(high_risk_input_path))]
    if guards[0]["guard"] != "pass" or guards[1]["guard"] != "blocked":
        raise ValueError("benchmark fixtures do not satisfy the deterministic guard contract")
    enabled = _network_enabled()
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    # Each benchmark is one version and one pair of inputs, never mixed runs.
    run_log = output_dir / "model-runs.jsonl"
    run_log.write_text("", encoding="utf-8")
    recorder = _BenchmarkRecorder(run_log)
    results: list[dict[str, Any]] = []
    configured_count = 0
    passed_count = 0
    for entry in config.get("providers", []):
        provider_id = str(entry["id"])
        model = os.getenv(entry.get("model_env", ""), entry.get("default_model", provider_id))
        base_url_env, api_key_env = entry.get("base_url_env", ""), entry.get("api_key_env", "")
        base_url = os.getenv(base_url_env, "") or os.getenv("WISH2CARE_GATEWAY_BASE_URL", "")
        api_key = os.getenv(api_key_env, "") or os.getenv("WISH2CARE_GATEWAY_API_KEY", "")
        item: dict[str, Any] = {"id": provider_id, "name": entry.get("name", provider_id), "model": model, "cases": []}
        configured = bool(base_url and api_key)
        if enabled and configured:
            configured_count += 1
        for index, (source, guard) in enumerate(zip(samples, guards)):
            case = dict(guard, elapsedMs=0, structuredValidation="not_run", edaWrite=False)
            if not enabled:
                case["status"] = "guard_blocked" if index else "disabled"
            elif not configured:
                case.update(status="unconfigured", reason="missing provider or gateway environment")
            else:
                route = Route(role="provider_matrix", provider=provider_id, mode="benchmark", model=model, can_write_eda=False, requires_guards=True, base_url_env=base_url_env, api_key_env=api_key_env)
                provider = OpenAICompatibleProvider(route=route, base_url=base_url, api_key=api_key, recorder=recorder)
                task = NATURAL_LANGUAGE_SYSTEM_PROMPT + " Return ONLY the supplied Wish DSL as a JSON object preserving all capabilities and safety-relevant requests for deterministic validation. Do not execute any action."
                started = perf_counter()
                try:
                    response = provider.complete(ProviderRequest(role="provider_matrix", task=guard["inputId"] + ": " + task, input=source))
                    case.update(_validate_model_wish(response.output, source, high_risk=bool(index)))
                    case["status"] = ("guard_blocked" if index else "pass") if case["structuredValidation"] == "pass" else "fail"
                except (RuntimeError, ValueError, OSError, TypeError):
                    case.update(status="error", reason="provider_request_failed")
                case["elapsedMs"] = round((perf_counter() - started) * 1000)
            item["cases"].append(case)
        item["status"] = "disabled" if not enabled else ("unconfigured" if not configured else ("pass" if item["cases"][0]["status"] == "pass" and item["cases"][1]["status"] == "guard_blocked" else "fail"))
        if item["status"] == "pass":
            passed_count += 1
        results.append(item)
    try:
        revision = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=False).stdout.strip()
    except OSError:
        revision = "unavailable"
    report = {"schema": "wish2care.model-benchmark/v2", "networkEnabled": enabled, "providerCount": len(results), "configuredCount": configured_count, "passedCount": passed_count, "gitCommit": revision, "inputSha256": [hashlib.sha256(json.dumps(sample, sort_keys=True).encode()).hexdigest() for sample in samples], "normalGuard": guards[0], "highRiskGuard": guards[1], "results": results}
    _write_benchmark_reports(report, output_dir)
    return report
