"""Line-oriented, lossless-enough parser for EasyEDA 4.1 .epcb2/.esch2."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any


def _records(path: str | Path):
    for line_number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if "||" not in line:
            continue
        left, right = line.split("||", 1)
        payload = left.strip()
        try:
            value = json.loads(payload)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            try:
                detail = json.loads(right.rstrip("|").strip())
                if isinstance(detail, dict):
                    value.update(detail)
            except json.JSONDecodeError:
                pass
            value["_line"] = line_number
            yield value


def parse_epcb2(path: str | Path) -> dict[str, Any]:
    components: dict[str, dict[str, Any]] = {}
    pads: list[dict[str, Any]] = []
    nets: list[dict[str, Any]] = []
    polygons: list[dict[str, Any]] = []
    for record in _records(path):
        kind = record.get("type")
        if kind == "COMPONENT":
            components[str(record.get("id", record.get("designator", len(components))))] = record
        elif kind == "PAD":
            pads.append({key: record.get(key) for key in ("id", "groupId", "netName", "layerId", "num", "centerX", "centerY", "locked", "_line")})
        elif kind == "NET":
            nets.append(record)
        elif kind in {"POLY", "FILL", "RECT", "CIRCLE"}:
            polygons.append(record)
    return {"schema": "wish2care.epcb2/v1", "path": str(path), "components": list(components.values()), "pads": pads, "nets": nets, "polygons": polygons, "record_count": sum(1 for _ in _records(path))}


def parse_esch2(path: str | Path) -> dict[str, Any]:
    parts = []; attributes = []; pins = []; wires = []
    for record in _records(path):
        kind = record.get("type")
        if kind == "PART": parts.append(record)
        elif kind == "ATTR": attributes.append(record)
        elif kind == "PIN": pins.append(record)
        elif kind in {"WIRE", "BUS"}: wires.append(record)
    return {"schema": "wish2care.esch2/v1", "path": str(path), "parts": parts, "attributes": attributes, "pins": pins, "wires": wires}
