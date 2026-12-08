"""Deterministic first-pass planner.

The LLM-facing layer can produce a WishSpec-shaped document, but this module is
intentionally deterministic: every hardware change is checked before it becomes
an artifact. It is the safety boundary between language and EDA tooling.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any
import json
from pathlib import Path
import re

from .catalog import BASE_COMPONENTS, CAPABILITY_COMPONENTS, CATALOG


@dataclass
class Issue:
    level: str
    code: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


def _number(value: Any, default: float = 0) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        m = re.search(r"[-+]?\d+(?:\.\d+)?", value)
        if m:
            return float(m.group())
    return default


def _outline(value: Any) -> tuple[float, float] | None:
    if not isinstance(value, str):
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)", value.lower())
    return (float(m.group(1)), float(m.group(2))) if m else None


def normalize_wish(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize user/LLM output without silently inventing requirements."""
    if not isinstance(raw, dict):
        raise ValueError("Wish DSL must be a JSON object")
    wish = dict(raw)
    wish.setdefault("project", "care_node_mini")
    wish.setdefault("goal", "privacy-first home care node")
    wish.setdefault("constraints", {})
    wish.setdefault("capabilities", [])
    wish.setdefault("locked", {})
    if not isinstance(wish["constraints"], dict) or not isinstance(wish["locked"], dict):
        raise ValueError("constraints and locked must be JSON objects")
    if not isinstance(wish["capabilities"], list):
        raise ValueError("capabilities must be a list")
    return wish


def _locked_values(document: dict[str, Any]) -> dict[str, Any]:
    locked = document.get("locked_constraints")
    if isinstance(locked, dict):
        return dict(locked)
    locked = document.get("locked")
    return dict(locked) if isinstance(locked, dict) else {}


def _resolve_baseline(reference: Any) -> tuple[dict[str, Any] | None, str | None]:
    """Load a local baseline without making network calls.

    ``revision_of`` may be an inline plan, a JSON path, or a case name. The
    case-name lookup is intentionally limited to repository-local fixtures so
    an LLM cannot cause an arbitrary file read.
    """
    if isinstance(reference, dict):
        return reference, "inline"
    if not isinstance(reference, str) or not reference.strip():
        return None, None
    value = reference.strip()
    candidates = []
    path = Path(value)
    if path.suffix.lower() == ".json":
        candidates.append(path)
    else:
        candidates.extend((Path("tests/cases") / f"{value}.json", Path("artifacts/generated") / value / "plan.json"))
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
            if not resolved.is_file() or len(resolved.parts) < 2:
                continue
            if not ("tests" in resolved.parts or "artifacts" in resolved.parts):
                continue
            return json.loads(resolved.read_text(encoding="utf-8")), str(resolved)
        except (OSError, json.JSONDecodeError):
            continue
    return None, value


def _component_diff(baseline: dict[str, Any], current_ids: list[str]) -> dict[str, Any]:
    if "components" not in baseline and "capabilities" in baseline:
        ids = BASE_COMPONENTS + [part for feature in baseline["capabilities"] for part in CAPABILITY_COMPONENTS.get(feature, [])]
        base_items = {part: dict(CATALOG[part], id=part) for part in ids}
    else:
        base_items = {item["id"]: item for item in baseline.get("components", []) if isinstance(item, dict) and item.get("id")}
    current_items = {cid: dict(CATALOG[cid], id=cid) for cid in current_ids}
    added = sorted(set(current_items) - set(base_items))
    removed = sorted(set(base_items) - set(current_items))
    changed = []
    for cid in sorted(set(current_items) & set(base_items)):
        before = {k: v for k, v in base_items[cid].items() if k != "id"}
        after = {k: v for k, v in current_items[cid].items() if k != "id"}
        if before != after:
            changed.append({"id": cid, "before": before, "after": after})
    return {"added": added, "removed": removed, "changed": changed}


def plan_wish(raw: dict[str, Any], baseline: dict[str, Any] | None = None) -> dict[str, Any]:
    wish = normalize_wish(raw)
    constraints = wish["constraints"]
    capabilities = list(dict.fromkeys(wish["capabilities"]))
    issues: list[Issue] = []

    baseline_reference = wish.get("revision_of")
    resolved_baseline = baseline
    resolved_reference = "argument" if baseline is not None else None
    if resolved_baseline is None and baseline_reference is not None:
        resolved_baseline, resolved_reference = _resolve_baseline(baseline_reference)
        if resolved_baseline is None:
            issues.append(Issue("error", "baseline_not_found", f"Cannot load revision baseline: {baseline_reference}"))

    component_ids = list(BASE_COMPONENTS)
    unknown = []
    for capability in capabilities:
        if capability in CAPABILITY_COMPONENTS:
            component_ids.extend(CAPABILITY_COMPONENTS[capability])
        else:
            unknown.append(capability)
    component_ids = list(dict.fromkeys(component_ids))

    if unknown:
        issues.extend(Issue("error", "unknown_capability", f"No catalog mapping for capability: {c}") for c in unknown)

    if constraints.get("camera") is True:
        issues.append(Issue("error", "privacy_camera", "This starter design forbids cameras; use privacy-preserving sensors."))
    if any(c in {"gas_valve", "door_lock", "mains_switch", "medical_dosing"} for c in capabilities):
        issues.append(Issue("error", "unsafe_actuator", "High-risk actuator requires an independent safety review and is not enabled in v0.1."))

    budget = _number(constraints.get("budget_rmb"), 800)
    total_cost = sum(float(CATALOG[c]["cost_rmb"]) for c in component_ids)
    if total_cost > budget:
        issues.append(Issue("error", "budget_exceeded", f"Estimated BOM {total_cost:.0f} RMB exceeds budget {budget:.0f} RMB."))

    outline = _outline(wish.get("locked", {}).get("board_outline"))
    if wish.get("locked", {}).get("board_outline") and outline is None:
        issues.append(Issue("error", "invalid_outline", "board_outline must look like '60x40mm'."))
    logic_voltage = str(constraints.get("logic_voltage", "3.3V"))
    if logic_voltage != "3.3V":
        issues.append(Issue("warning", "logic_voltage_review", f"Catalog assumes 3.3V logic; requested {logic_voltage}."))

    power_source = str(constraints.get("power", constraints.get("power_source", "usb_c_5v")))
    if power_source not in {"usb_c_5v", "5V_USB-C", "usb-c"}:
        issues.append(Issue("warning", "power_source_review", f"Power source '{power_source}' needs an electrical review."))

    workflows = []
    if "night_light" in capabilities and "detect_presence" in capabilities:
        workflows.append({"name": "night_departure_light", "trigger": "presence_after_quiet_hours", "actions": ["turn_on_night_light", "record_event"], "fallback": "local_rule"})
    if "detect_water_leak" in capabilities:
        workflows.append({"name": "water_leak_alert", "trigger": "water_leak_detected", "actions": ["sound_local_alarm", "notify_caregiver"], "fallback": "local_alarm"})
    if "emergency_button" in capabilities:
        workflows.append({"name": "emergency_button", "trigger": "button_pressed", "actions": ["sound_local_alarm", "notify_caregiver"], "fallback": "local_alarm"})
    if "detect_presence" in capabilities:
        workflows.append({"name": "no_activity_check", "trigger": "unexpected_long_inactivity", "actions": ["ask_voice_check", "escalate_if_no_response"], "fallback": "local_rule"})

    requirements = [
        {"id": "REQ-001", "text": "No camera is required for the starter design.", "acceptance": "camera=false"},
        {"id": "REQ-002", "text": "Local safety workflows remain available without internet.", "acceptance": "offline fallback present"},
        {"id": "REQ-003", "text": f"Estimated BOM is at or below {budget:.0f} RMB.", "acceptance": f"estimated_cost <= {budget:.0f}"},
    ]
    for i, capability in enumerate(capabilities, 4):
        requirements.append({"id": f"REQ-{i:03d}", "text": f"Support capability: {capability}.", "acceptance": "mapped component and workflow or explicit review"})

    components = []
    for cid in component_ids:
        item = dict(CATALOG[cid])
        item["id"] = cid
        components.append(item)

    locked_constraints = dict(wish.get("locked", {}))
    revision = None
    if resolved_baseline is not None:
        baseline_locked = _locked_values(resolved_baseline)
        for key, expected in baseline_locked.items():
            actual = locked_constraints.get(key)
            if actual != expected:
                issues.append(Issue("error", "locked_constraint_changed", f"Revision cannot change locked constraint '{key}': expected {expected!r}, got {actual!r}."))
                locked_constraints[key] = expected
        revision = {
            "revision_of": baseline_reference,
            "baseline_reference": resolved_reference,
            "diff": _component_diff(resolved_baseline, component_ids),
        }

    status = "blocked" if any(i.level == "error" for i in issues) else "ready_for_review"
    return {
        "schema": "wish2care.plan/v0.1",
        "project": wish["project"],
        "goal": wish["goal"],
        "input": wish,
        "requirements": requirements,
        "components": components,
        "estimated_cost_rmb": round(total_cost, 2),
        "locked_constraints": locked_constraints,
        "revision": revision,
        "workflows": workflows,
        "validation": {"status": status, "issues": [i.to_dict() for i in issues]},
        "next_steps": ["Review the plan", "Generate or update the EDA project", "Run ERC/DRC and hardware tests"],
    }
