from __future__ import annotations
import json
from pathlib import Path
from typing import Any
from .epcb_parser import parse_epcb2
from .firmware_ast import parse_firmware
from .rules_electrical import check_electrical
from .rules_interface_layout import check_interface_layout


def audit_project(pcb: str | Path, firmware: str | Path) -> dict[str, Any]:
    pcb_path = Path(pcb)
    if pcb_path.suffix.lower() == ".eprj3":
        candidates = list(pcb_path.parent.rglob("*.epcb2"))
        board = parse_epcb2(candidates[0]) if candidates else {"path": str(pcb_path), "pads": [], "components": []}
    else:
        board = parse_epcb2(pcb_path)
    fw = parse_firmware(firmware)
    raw_violations = check_electrical(board, fw) + check_interface_layout(board, fw)
    violations = []
    seen = set()
    for violation in raw_violations:
        key = (violation.get("code"), violation.get("message"))
        if key not in seen:
            seen.add(key); violations.append(violation)
    return {"schema": "wish2care.silent-bug-hunter/v1", "pcb": str(pcb), "firmware": str(firmware), "rules": [f"SBH-{i:03d}" for i in range(1, 11)], "violations": violations, "status": "pass" if not violations else "fail", "parser": {"pads": len(board.get("pads", [])), "components": len(board.get("components", []))}}
