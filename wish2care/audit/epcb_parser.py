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
        if right.strip() in ("", "|"):
            value["_removed"] = True
        value["_line"] = line_number; yield value

def _device_name(value: Any) -> tuple[str, str | None]:
    if isinstance(value, dict): name = str(value.get("name", ""))
    else:
        try:
            parsed = json.loads(str(value))
            name = str(parsed.get("name", "")) if isinstance(parsed, dict) else str(value or "")
        except (ValueError, TypeError):
            name = str(value or "")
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
    attribute_ops: dict[str, dict[str, Any]] = {}
    board_uuid = pcb_uuid = ""
    errors = []
    for record in records:
        kind = record.get("type")
        if kind == "DOCHEAD":
            active_doc = str(record.get("docType", ""))
            if active_doc == "PCB":
                if pcb_uuid:
                    errors.append("multiple main PCB documents")
                pcb_uuid = str(record.get("uuid", ""))
            current_device_uuid = str(record.get("uuid", "")) if active_doc == "DEVICE" else ""
            continue
        if active_doc == "PCB" and kind == "META":
            board_uuid = str(record.get("board", ""))
        if active_doc == "DEVICE" and kind == "META":
            attrs = dict(record.get("attributes", {}))
            if current_device_uuid in device_attrs and device_attrs[current_device_uuid] != attrs:
                errors.append(f"conflicting embedded device definitions: {current_device_uuid}")
            device_attrs[current_device_uuid] = attrs
        if kind == "ATTR" and active_doc == "PCB":
            attr_id = str(record.get("id") or ("line:" + str(record["_line"])))
            if record.get("_removed"):
                attribute_ops.pop(attr_id, None)
            elif record.get("parentId"):
                attribute_ops[attr_id] = record
        elif kind == "COMPONENT" and active_doc == "PCB": components[str(record.get("id", len(components)))] = dict(record)
        elif kind == "PAD" and active_doc == "PCB":
            pad = dict(record); pad["x_mm"] = float(record.get("centerX", 0)) / 39.37007874015748; pad["y_mm"] = float(record.get("centerY", 0)) / 39.37007874015748; pads.append(pad)
        elif kind == "PAD_NET" and active_doc == "PCB":
            ident = str(record.get("id", ""))
            try:
                payload = json.loads(ident)
                component_id, pin_number, pad_id = str(payload[1]), str(payload[2]), str(payload[3])
                net_name = str(record.get("padNet") or "")
                pad_nets[pad_id] = net_name
                pad_net_records[f"{component_id}:{pad_id}"] = {"component_id": component_id, "pin": pin_number, "net": net_name}
                # In a saved PCB, physical PAD records live in the referenced
                # FOOTPRINT document.  PAD_NET is therefore the authoritative
                # board-level pin/net edge and must still be represented.
                if not any(str(item.get("id")) == pad_id and str(item.get("component_id")) == component_id for item in pads):
                    pads.append({"id": pad_id, "component_id": component_id, "pin": pin_number, "netName": net_name, "x_mm": None, "y_mm": None})
            except (ValueError, TypeError, IndexError, KeyError):
                errors.append(f"invalid PAD_NET at line {record['_line']}")
        elif kind == "NET" and active_doc == "PCB": nets.append(record)
        elif kind in {"POLY", "FILL", "RECT", "CIRCLE"} and active_doc == "PCB": polygons.append(record)
    # LCEDA 4.1 stores the device UUID as a separate ATTR operation on
    # PCB instances. A display name is not a purchasing identifier.
    for attr in attribute_ops.values():
        attrs_by_parent.setdefault(str(attr["parentId"]), []).append(attr)
    for ref, component in components.items():
        children = attrs_by_parent.get(ref, [])
        fields = {a.get("key"): a.get("value") for a in children}
        designator = fields.get("Designator")
        inline = component.get("attrs") or {}
        label = inline.get("DeviceName", "")
        if isinstance(label, str):
            try:
                descriptor = json.loads(label)
            except ValueError:
                descriptor = {}
        else:
            descriptor = label
        if not isinstance(descriptor, dict):
            descriptor = {}
        references = {str(a["value"]) for a in children
                      if a.get("key") == "Device" and a.get("value")}
        references.update(str(x) for x in (inline.get("Device"), descriptor.get("uuid")) if x)
        conflict = len(references) > 1
        if conflict:
            errors.append(f"{designator or ref}: conflicting device references")
        uid = next(iter(references)) if len(references) == 1 else ""
        device = device_attrs.get(uid, {})
        name, legacy = _device_name(descriptor if descriptor else (label if isinstance(label, str) else ""))
        name = str(device.get("Manufacturer Part") or device.get("LCSC Part Name") or name)
        sku = device.get("Supplier Part")
        alternatives = {str(a["value"]) for a in children
                        if a.get("key") == "Supplier Part" and a.get("value")}
        alternatives.update(str(v) for v in (sku, inline.get("Supplier Part"), legacy) if v)
        if len(alternatives) > 1:
            errors.append(f"{designator or ref}: conflicting supplier parts")
            conflict = True
        if not references and device_attrs:
            errors.append(f"{designator or ref}: missing embedded device reference")
            conflict = True
        if uid and not device:
            errors.append(f"{designator or ref}: unresolved embedded device")
            conflict = True
        if conflict:
            lcsc, binding = None, "unresolved"
        elif device and sku:
            lcsc, binding = str(sku), "embedded-device"
        elif alternatives:
            lcsc, binding = next(iter(alternatives)), "unverified-attribute"
        else:
            # Old, library-free files remain readable, not EDA identity proof.
            lcsc = _lcsc_for_name(name) if not device_attrs else None
            binding = "legacy-name-inference" if lcsc else "unresolved"
        component["device_uuid"] = uid
        component["device_binding"] = binding
        component["value"] = (fields.get("Value") or device.get("Value") or
                              fields.get("Remark") or fields.get("Description") or name)
        component.update({"ref": designator or ref, "designator": designator or ref, "device_name": name, "lcsc_id": lcsc, "x_mm": float(component.get("x", 0)) / 39.37007874015748, "y_mm": float(component.get("y", 0)) / 39.37007874015748, "pin_nets": {}})
    for pad in pads:
        component_id = str(pad.get("component_id", pad.get("groupId", "")))
        mapping = pad_net_records.get(f"{component_id}:{pad.get('id')}", {})
        pad["netName"] = pad.get("netName") or mapping.get("net", "")
        pad["component_id"] = mapping.get("component_id", pad.get("groupId"))
        pad["pin"] = mapping.get("pin", str(pad.get("num", "")))
        component = components.get(str(pad["component_id"]))
        if component and pad["netName"]:
            previous = component["pin_nets"].get(str(pad["pin"]))
            if previous and previous != pad["netName"]:
                errors.append(f"{component['ref']}.{pad['pin']} assigned to conflicting nets")
            component["pin_nets"][str(pad["pin"])] = pad["netName"]
    return {"schema": "wish2care.epcb2/v3", "pcb_uuid": pcb_uuid, "board_uuid": board_uuid, "errors": errors, "path": str(path), "components": list(components.values()), "pads": pads, "nets": nets, "polygons": polygons, "pad_net_map": pad_nets, "pad_net_records": pad_net_records, "record_count": len(records)}

def parse_esch2(path: str | Path) -> dict[str, Any]:
    records = list(_records(path)); parts = [r for r in records if r.get("type") == "PART"]; attributes = [r for r in records if r.get("type") == "ATTR"]; pins = [r for r in records if r.get("type") == "PIN"]; wires = [r for r in records if r.get("type") in {"WIRE", "BUS"}]; return {"schema": "wish2care.esch2/v2", "path": str(path), "parts": parts, "attributes": attributes, "pins": pins, "wires": wires, "record_count": len(records)}
