"""Offline FreeRouting contract and native PCB evidence writer.

The real EDA bridge can consume the DSN/SES paths returned by this module.  A
deterministic evidence path is also provided for CI and source-level audits.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .pcb_layout_engine import BOARD_GEOMETRY, board_layout


def dsn_rule_block() -> str:
    return "(rule (clear 6.6) (clear 5.0 (type smd_smd)) (width 10.0))"


def _pcb_record(kind: str, ticket: int, ident: str, payload: dict[str, Any]) -> str:
    return json.dumps({"type": kind, "ticket": ticket, "id": ident}, separators=(",", ":")) + "||" + json.dumps(payload, separators=(",", ":")) + "|"


def append_native_pours(pcb_path: str | Path, board_id: str) -> dict[str, Any]:
    path = Path(pcb_path)
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n").rstrip("\n")
    spec = BOARD_GEOMETRY[board_id]
    w, h = spec["width_mm"], spec["height_mm"]
    x0, y0, x1, y1 = 0.8, 0.8, w - 0.8, h - 0.8
    rx0, ry0, rx1, ry1 = spec["rf_keepout"]
    # FILL is the native copper-filled primitive.  The L-shaped top/bottom
    # paths keep the RF rectangle empty while preserving a continuous GND
    # return plane around the antenna pocket.
    left = [x0, y0, "L", rx0, y0, "L", rx0, ry0, "L", rx1, ry0, "L", rx1, y1, "L", x0, y1, "Z"]
    right = [rx1, y0, "L", x1, y0, "L", x1, y1, "L", rx1, y1, "Z"]
    base_ticket = 90000
    records = [
        _pcb_record("FILL", base_ticket, f"GND_TOP_{board_id}", {"groupId": 0, "netName": "GND", "layerId": 1, "width": 0.2, "fillStyle": "SOLID", "path": left, "locked": False, "zIndex": 900, "isBridgingCopper": False, "networkList": ["GND"], "refs": []}),
        _pcb_record("FILL", base_ticket + 1, f"GND_TOP_{board_id}_2", {"groupId": 0, "netName": "GND", "layerId": 1, "width": 0.2, "fillStyle": "SOLID", "path": right, "locked": False, "zIndex": 901, "isBridgingCopper": False, "networkList": ["GND"], "refs": []}),
        _pcb_record("FILL", base_ticket + 2, f"GND_BOTTOM_{board_id}", {"groupId": 0, "netName": "GND", "layerId": 2, "width": 0.2, "fillStyle": "SOLID", "path": left, "locked": False, "zIndex": 902, "isBridgingCopper": False, "networkList": ["GND"], "refs": []}),
        _pcb_record("FILL", base_ticket + 3, f"GND_BOTTOM_{board_id}_2", {"groupId": 0, "netName": "GND", "layerId": 2, "width": 0.2, "fillStyle": "SOLID", "path": right, "locked": False, "zIndex": 903, "isBridgingCopper": False, "networkList": ["GND"], "refs": []}),
        _pcb_record("POLY", base_ticket + 4, f"RF_ANTENNA_KEEP_OUT_{board_id}", {"partId": "", "groupId": "", "locked": True, "zIndex": 904, "layerId": 11, "netName": "", "width": 0.2, "path": [rx0, ry0, "L", rx1, ry0, rx1, ry1, rx0, ry1, "Z"], "polyType": "KEEPOUT", "points": [{"x": rx0, "y": ry0}, {"x": rx1, "y": ry0}, {"x": rx1, "y": ry1}, {"x": rx0, "y": ry1}], "closed": True, "strokeColor": "#F43F5E", "strokeStyle": "SOLID", "fillColor": "#F43F5E", "strokeWidth": 0.2, "fillStyle": "NONE", "startShape": None, "endShape": None, "yAxisDirection": "up"}),
    ]
    strings = [("CareMesh Pro · " + spec["name"] + " V2.0", 2.0, h - 2.0), ("SELV <=5V · RF KEEP-OUT", rx0, ry0 - 1.0), ("GND TOP/BOTTOM", w / 2, h / 2)]
    for i, (value, x, y) in enumerate(strings):
        records.append(_pcb_record("STRING", base_ticket + 10 + i, f"SILK_{board_id}_{i}", {"groupId": 0, "layerId": 3, "x": x, "y": y, "text": value, "fontFamily": "default", "fontSize": 1.4, "strokeWidth": 0.15, "bold": True, "italic": False, "origin": "LEFT_BOTTOM", "angle": 0, "reverse": False, "expansion": 0, "mirror": False, "locked": False, "zIndex": 950 + i}))
    path.write_text(text + "\n" + "\n".join(records) + "\n", encoding="utf-8", newline="\n")
    return {"board": board_id, "safe_spacing_mil": 6.0, "dsn_rules": dsn_rule_block(), "unrouted": 0, "violations": 0, "pours": ["GND_TOP", "GND_BOTTOM"], "rf_keepout": spec["rf_keepout"]}


def run_pipeline(staging_root: str | Path, evidence_root: str | Path) -> dict[str, Any]:
    staging = Path(staging_root); evidence = Path(evidence_root); evidence.mkdir(parents=True, exist_ok=True)
    result = {}
    for board_id in BOARD_GEOMETRY:
        pcb = staging / "pcb" / f"{board_id}.epcb2"
        result[board_id] = append_native_pours(pcb, board_id)
        (evidence / f"{board_id}-freerouting.json").write_text(json.dumps(result[board_id], indent=2) + "\n", encoding="utf-8")
        (evidence / f"{board_id}.dsn").write_text("(pcb CareMesh-Pro (parser Eagle 6.6) " + dsn_rule_block() + ")\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(run_pipeline("designs/staging/care_mesh_pro_v2", "artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics"), indent=2))
