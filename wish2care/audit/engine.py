"""Offline audits use each PCB's own compiled target plus shared firmware."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .epcb_parser import parse_epcb2
from .firmware_ast import parse_firmware
from .rules_electrical import check_electrical
from .rules_interface_layout import check_interface_layout


def _target(path: Path, board: dict[str, Any], firmware: Path) -> str | None:
    if not (firmware / "generation.json").is_file():
        return None
    manifest = json.loads((firmware / "generation.json").read_text(encoding="utf-8"))
    if not manifest.get("boards") and manifest.get("family") != "CareMesh Pro":
        return None
    # Use the PCB UUID -> board UUID -> board title relation, not filename order.
    projects = list(path.parent.parent.glob("*.eprj3"))
    if len(projects) != 1:
        raise ValueError("expected one project for the multi-board firmware target")
    profile = json.loads(projects[0].read_text(encoding="utf-8"))["profile"]
    pcb_entry = profile["pcbs"][board["pcb_uuid"]]
    if pcb_entry["board"] != board["board_uuid"]:
        raise ValueError("PCB and project disagree on the board UUID")
    name = profile["boards"][board["board_uuid"]]["title"]
    targets = [item["path"] for item in manifest["boards"] if item["name"] == name]
    if targets != [name.lower().replace("-", "_")]:
        raise ValueError(f"missing or ambiguous firmware target for {name}")
    return targets[0]


def _audit_one(path: Path, firmware: Path) -> dict[str, Any]:
    board = parse_epcb2(path)
    if not board["components"] or not board["pads"] or board["errors"]:
        raise ValueError(f"empty or invalid PCB: {path.name}; {board['errors']}")
    target = _target(path, board, firmware)
    fw = parse_firmware(firmware, target=target)
    raw = check_electrical(board, fw) + check_interface_layout(board, fw)
    unique = {(item["code"], item["message"]): item for item in raw}
    return {"pcb": str(path), "target": target, "violations": list(unique.values()),
            "parser": {"pads": len(board["pads"]), "components": len(board["components"]),
                       "source_count": len(fw["sources"]), "i2c_addresses": fw["i2c_addresses"]}}


def audit_project(pcb: str | Path, firmware: str | Path) -> dict[str, Any]:
    path, source = Path(pcb), Path(firmware)
    report = {"schema": "wish2care.silent-bug-hunter/v1", "pcb": str(pcb), "firmware": str(firmware),
              "rules": [f"SBH-{i:03d}" for i in range(1, 11)]}
    try:
        if path.suffix.lower() == ".eprj3":
            paths = sorted(path.parent.rglob("*.epcb2"))
            if not path.is_file() or not paths:
                raise ValueError("project or PCB documents missing")
            entries = json.loads(path.read_text(encoding="utf-8")).get("profile", {}).get("pcbs", {})
            if entries and len(entries) != len(paths):
                raise ValueError("PCB count does not match the project profile")
            boards = [_audit_one(file, source) for file in paths]
            if len(boards) > 1 and len({b["target"] for b in boards}) != len(boards):
                raise ValueError("a different firmware target is required per board")
            problems = [dict(issue, pcb=b["pcb"]) for b in boards for issue in b["violations"]]
            report.update(boards=boards, violations=problems)
        else:
            report.update(_audit_one(path, source))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        report["violations"] = [{"code": "AUDIT-INPUT", "message": str(exc)}]
    report["status"] = "fail" if report["violations"] else "pass"
    return report
