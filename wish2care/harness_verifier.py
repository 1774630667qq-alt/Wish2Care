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


def _ports(board: dict[str, Any]) -> dict[str, dict[str, str]]:
    ports = {}
    for component in board.get("components", []):
        name = component.get("ref", "")
        if not name.startswith("J"):
            continue
        if name in ports:
            raise ValueError(f"ambiguous connector: {name}")
        ports[name] = dict(component.get("pin_nets", {}))
    return ports


def check_connectors(boards: dict[str, dict]) -> list[dict]:
    hub = _ports(boards["CareCore-Hub"])
    wet = _ports(boards["CareSentinel-Wet"])
    pager = _ports(boards["CarePager-Mate"])
    bus = {"1": "RS485_A", "2": "RS485_B", "3": "GND"}
    local = {"J1": {"1": "VBAT", "2": "GND"},
             "J3": {"1": "DOOR_CONTACT", "2": "GND"},
             "J4": {"1": "3V3", "2": "WATER_ADC"},
             "J5": {"1": "VBAT", "2": "RADAR_RETURN", "3": "RADAR_OUT", "4": "GND"}}
    loop = {"J6": {"1": "EOLR1_ADC", "2": "EOLR2_ADC", "3": "GND"},
            "J5": {"1": "VREF_DIV", "4": "CT_SENSE"}}
    wet_nets = {net for item in boards["CareSentinel-Wet"].get("components", [])
                for net in item.get("pin_nets", {}).values()}
    return [
        {"name": "RS485_CORE_PAGER", "domain": "wired_rs485", "ports": "J4 ↔ J4",
         "ok": hub.get("J4") == bus == pager.get("J4"), "expected": bus,
         "source": hub.get("J4"), "target": pager.get("J4")},
        {"name": "WET_ESP_NOW_ISOLATION", "domain": "wireless_isolation",
         "ok": not (wet_nets & {"RS485_A", "RS485_B"}) and all(wet.get(k) == v for k, v in local.items()),
         "physical_cable": False, "expected": local, "local_connectors": wet},
        {"name": "CORE_EXTERNAL_EOLR_SCT013", "domain": "external_safety_loop",
         "ok": all(hub.get(k) == v for k, v in loop.items()),
         "expected": loop, "actual": {port: hub.get(port) for port in loop}},
    ]


def verify_live_harness(
    pcb_paths: dict[str, str | Path], output: str | Path | None = None
) -> dict[str, Any]:
    """Resolve external harnesses by actual connector and pad, not board-wide net presence."""
    boards = {name: parse_epcb2(path) for name, path in pcb_paths.items()}
    reports = check_connectors(boards)
    errors = {name: b["errors"] for name, b in boards.items() if b.get("errors")}
    report = {"schema": "wish2care.live-harness-verification/v2", "errors": errors,
              "ok": not errors and all(item["ok"] for item in reports),
              "boards": {name: {"components": len(board["components"]), "pads": len(board["pads"])}
                         for name, board in boards.items()}, "links": reports}
    if output:
        path = Path(output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report
