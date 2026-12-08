"""Offline parser for EasyEDA 4.1 line-oriented ``.epcb2``/``.esch2`` files."""
from __future__ import annotations
import json, re
from pathlib import Path
from typing import Any
from ..catalog import CATALOG

def _records(path: str | Path):
    for line_number, line in enumerate(Path(path).read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if "||" not in line: continue
        left, right = line.split("||", 1)
        try: value = json.loads(left.strip())
        except json.JSONDecodeError: continue
        if not isinstance(value, dict): continue
        try:
            detail = json.loads(right.rstrip("|").strip())
            if isinstance(detail, dict): value.update(detail)
        except json.JSONDecodeError: pass
        value["_line"] = line_number; yield value

def _device_name(value: Any) -> tuple[str, str | None]:
    if isinstance(value, dict): name = str(value.get("name", ""))
    else:
        try: name = str(json.loads(str(value)).get("name", ""))
        except (ValueError, TypeError, json.JSONDecodeError): name = str(value or "")
    match = re.search(r"(?:_|-)(C\d+)$", name)
    return name, match.group(1) if match else None

def _lcsc_for_name(name: str) -> str | None:
    for item in CATALOG.values():
        if item.get("name") == name or str(item.get("name", "")).split("_")[0] == name: return item.get("lcsc_id")
    return None

def parse_epcb2(path: str | Path) -> dict[str, Any]:
    records = list(_records(path)); components: dict[str, dict[str, Any]] = {}; attrs_by_parent: dict[str, list[dict[str, Any]]] = {}; pad_nets: dict[str, str] = {}; pads: list[dict[str, Any]] = []; nets: list[dict[str, Any]] = []; polygons: list[dict[str, Any]] = []
    for record in records:
        kind = record.get("type")
        if kind == "ATTR" and record.get("parentId"): attrs_by_parent.setdefault(str(record["parentId"]), []).append(record)
        elif kind == "COMPONENT": components[str(record.get("id", len(components)))] = dict(record)
        elif kind == "PAD":
            pad = dict(record); pad["x_mm"] = float(record.get("centerX", 0)) / 39.37007874015748; pad["y_mm"] = float(record.get("centerY", 0)) / 39.37007874015748; pads.append(pad)
        elif kind == "PAD_NET":
            ident = str(record.get("id", ""))
            try: payload = json.loads(ident); pad_nets[str(payload[-1])] = str(record.get("padNet", ""))
            except (json.JSONDecodeError, TypeError): pass
        elif kind == "NET": nets.append(record)
        elif kind in {"POLY", "FILL", "RECT", "CIRCLE"}: polygons.append(record)
    for ref, component in components.items():
        attrs = attrs_by_parent.get(ref, []); designator = next((a.get("value") for a in attrs if a.get("key") == "Designator"), None)
        name, lcsc = _device_name(component.get("attrs", {}).get("DeviceName", "")); component.update({"ref": designator or ref, "designator": designator or ref, "device_name": name, "lcsc_id": lcsc or _lcsc_for_name(name), "x_mm": float(component.get("x", 0)) / 39.37007874015748, "y_mm": float(component.get("y", 0)) / 39.37007874015748})
    for pad in pads:
        pad["netName"] = pad.get("netName") or pad_nets.get(str(pad.get("id")), "")
        pad["component_id"] = pad.get("groupId")
    return {"schema": "wish2care.epcb2/v2", "path": str(path), "components": list(components.values()), "pads": pads, "nets": nets, "polygons": polygons, "pad_net_map": pad_nets, "record_count": len(records)}

def parse_esch2(path: str | Path) -> dict[str, Any]:
    records = list(_records(path)); parts = [r for r in records if r.get("type") == "PART"]; attributes = [r for r in records if r.get("type") == "ATTR"]; pins = [r for r in records if r.get("type") == "PIN"]; wires = [r for r in records if r.get("type") in {"WIRE", "BUS"}]; return {"schema": "wish2care.esch2/v2", "path": str(path), "parts": parts, "attributes": attributes, "pins": pins, "wires": wires, "record_count": len(records)}
