from __future__ import annotations
import json
from pathlib import Path
from typing import Any, Iterable

from .audit.epcb_parser import parse_epcb2


EXPECTED_RS485 = ["A", "B", "GND"]


def verify_harness(source: Iterable[str], target: Iterable[str], expected: list[str] | None = None) -> dict[str, Any]:
    expected = expected or EXPECTED_RS485
    source = list(source); target = list(target)
    errors = []
    if source != expected:
        errors.append({"code": "SOURCE_ORDER", "expected": expected, "actual": source})
    if target != expected:
        errors.append({"code": "MIRROR_SHORT", "expected": expected, "actual": target})
    return {"ok": not errors, "errors": errors, "source": source, "target": target, "expected": expected}


def verify_links(links: Iterable[dict[str, Any]]) -> dict[str, Any]:
    reports = [verify_harness(item.get("source_pins", []), item.get("target_pins", []), item.get("expected")) for item in links]
    return {"ok": all(item["ok"] for item in reports), "links": reports}


def _board_nets(board: dict[str, Any]) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for component in board.get("components", []):
        result[str(component.get("ref", "?"))] = [str(net) for net in (component.get("pin_nets") or {}).values()]
    return result


def verify_live_harness(
    pcb_paths: dict[str, str | Path],
    output: str | Path | None = None,
) -> dict[str, Any]:
    """Verify the revised physical harness contract from saved `.epcb2` files.

    The report distinguishes a real wired link, a deliberate wireless domain,
    and an external loop. Missing or damaged live net names remain failures.
    """
    boards = {name: parse_epcb2(path) for name, path in pcb_paths.items()}
    core, wet, pager = boards.get("CareCore-Hub", {}), boards.get("CareSentinel-Wet", {}), boards.get("CarePager-Mate", {})
    core_nets, wet_nets, pager_nets = _board_nets(core), _board_nets(wet), _board_nets(pager)
    def contains(nets: dict[str, list[str]], required: Iterable[str]) -> bool:
        flat = {value for values in nets.values() for value in values}
        return set(required) <= flat
    reports = [
        {"name": "RS485_CORE_PAGER", "domain": "wired_rs485", "ok": contains(core_nets, ("RS485_A", "RS485_B", "GND")) and contains(pager_nets, ("RS485_A", "RS485_B", "GND")), "source": core_nets, "target": pager_nets},
        {"name": "WET_ESP_NOW_ISOLATION", "domain": "wireless_isolation", "ok": not contains(wet_nets, ("RS485_A", "RS485_B")), "physical_cable": False, "local_connectors": sorted(wet_nets)},
        {"name": "CORE_EXTERNAL_EOLR_SCT013", "domain": "external_safety_loop", "ok": contains(core_nets, ("EOLR1_ADC", "EOLR2_ADC", "VREF_DIV", "CT_SENSE", "GND")), "required": ["EOLR1_ADC", "EOLR2_ADC", "VREF_DIV", "CT_SENSE", "GND"]},
    ]
    report = {"schema": "wish2care.live-harness-verification/v1", "ok": all(item["ok"] for item in reports), "boards": {name: {"components": len(board.get("components", [])), "pads": len(board.get("pads", []))} for name, board in boards.items()}, "links": reports}
    if output:
        path = Path(output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report
