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
    records = list(_records(path)); components: dict[str, dict[str, Any]] = {}; attrs_by_parent: dict[str, list[dict[str, Any]]] = {}; pad_nets: dict[str, str] = {}; pad_net_records: dict[str, dict[str, Any]] = {}; pads: list[dict[str, Any]] = []; nets: list[dict[str, Any]] = []; polygons: list[dict[str, Any]] = []; active_doc = ""
    device_attrs: dict[str, dict[str, Any]] = {}
    current_device_uuid = ""
    for record in records:
        kind = record.get("type")
        if kind == "DOCHEAD":
            active_doc = str(record.get("docType", ""))
            current_device_uuid = str(record.get("uuid", "")) if active_doc == "DEVICE" else ""
            continue
        if active_doc == "DEVICE" and kind == "META":
            device_attrs[current_device_uuid] = dict(record.get("attributes", {}))
        if kind == "ATTR" and record.get("parentId") and active_doc == "PCB": attrs_by_parent.setdefault(str(record["parentId"]), []).append(record)
        elif kind == "COMPONENT" and active_doc == "PCB": components[str(record.get("id", len(components)))] = dict(record)
        elif kind == "PAD" and active_doc == "PCB":
            pad = dict(record); pad["x_mm"] = float(record.get("centerX", 0)) / 39.37007874015748; pad["y_mm"] = float(record.get("centerY", 0)) / 39.37007874015748; pads.append(pad)
        elif kind == "PAD_NET" and active_doc == "PCB":
            ident = str(record.get("id", ""))
            try:
                payload = json.loads(ident)
                component_id, pin_number, pad_id = str(payload[1]), str(payload[2]), str(payload[3])
                net_name = str(record.get("padNet", ""))
                pad_nets[pad_id] = net_name
                pad_net_records[f"{component_id}:{pad_id}"] = {"component_id": component_id, "pin": pin_number, "net": net_name}
                # In a saved PCB, physical PAD records live in the referenced
                # FOOTPRINT document.  PAD_NET is therefore the authoritative
                # board-level pin/net edge and must still be represented.
                if not any(str(item.get("id")) == pad_id and str(item.get("component_id")) == component_id for item in pads):
                    pads.append({"id": pad_id, "component_id": component_id, "pin": pin_number, "netName": net_name, "x_mm": None, "y_mm": None})
            except (json.JSONDecodeError, TypeError): pass
        elif kind == "NET" and active_doc == "PCB": nets.append(record)
        elif kind in {"POLY", "FILL", "RECT", "CIRCLE"} and active_doc == "PCB": polygons.append(record)
    for ref, component in components.items():
        attrs = attrs_by_parent.get(ref, []); designator = next((a.get("value") for a in attrs if a.get("key") == "Designator"), None)
        raw_device = str(component.get("attrs", {}).get("Device", ""))
        device = device_attrs.get(raw_device, {})
        name, lcsc = _device_name(component.get("attrs", {}).get("DeviceName", ""))
        name = str(device.get("Manufacturer Part") or device.get("LCSC Part Name") or name)
        lcsc = str(device.get("Supplier Part") or lcsc or _lcsc_for_name(name)) if (device.get("Supplier Part") or lcsc or _lcsc_for_name(name)) else None
        component.update({"ref": designator or ref, "designator": designator or ref, "device_name": name, "lcsc_id": lcsc, "x_mm": float(component.get("x", 0)) / 39.37007874015748, "y_mm": float(component.get("y", 0)) / 39.37007874015748, "pin_nets": {}})
    for pad in pads:
        component_id = str(pad.get("component_id", pad.get("groupId", "")))
        mapping = pad_net_records.get(f"{component_id}:{pad.get('id')}", {})
        pad["netName"] = pad.get("netName") or mapping.get("net", "")
        pad["component_id"] = mapping.get("component_id", pad.get("groupId"))
        pad["pin"] = mapping.get("pin", str(pad.get("num", "")))
        component = components.get(str(pad["component_id"]))
        if component and pad["netName"]:
            component.setdefault("pin_nets", {})[str(pad["pin"])] = pad["netName"]
    for component in components.values():
        attrs = attrs_by_parent.get(str(component.get("id")), [])
        component["value"] = next((a.get("value") for a in attrs if a.get("key") in {"Value", "Remark", "Description"}), "") or device_attrs.get(str(component.get("attrs", {}).get("Device", "")), {}).get("Value", component.get("device_name", ""))
    return {"schema": "wish2care.epcb2/v3", "path": str(path), "components": list(components.values()), "pads": pads, "nets": nets, "polygons": polygons, "pad_net_map": pad_nets, "pad_net_records": pad_net_records, "record_count": len(records)}

def parse_esch2(path: str | Path) -> dict[str, Any]:
    records = list(_records(path)); parts = [r for r in records if r.get("type") == "PART"]; attributes = [r for r in records if r.get("type") == "ATTR"]; pins = [r for r in records if r.get("type") == "PIN"]; wires = [r for r in records if r.get("type") in {"WIRE", "BUS"}]; return {"schema": "wish2care.esch2/v2", "path": str(path), "parts": parts, "attributes": attributes, "pins": pins, "wires": wires, "record_count": len(records)}
