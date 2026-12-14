"""Reconcile component display formulas and BOM identity on both sides of Import Changes."""
from __future__ import annotations

from pathlib import Path
import json

from tools.eda_boundary.native_records import effective_records, parse_record


def _dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def device_template(sku, library, current):
    """Keep embedded library UUIDs and actual land patterns, including legacy C15127."""
    target = current[sku]
    if target["componentCode"] != sku:
        raise ValueError("supplier code mismatch")
    model = target["componentModel"]
    if library.get("Manufacturer Part") not in (None, "", model):
        if (sku, library["Manufacturer Part"], model) != ("C2290", "KT-0603白灯", "KT-0603W"):
            raise ValueError("unexpected model substitution " + sku)
    attrs = {"Manufacturer": target["componentBrand"], "Manufacturer Part": model,
             "Supplier": "LCSC", "Name": "={Manufacturer Part}"}
    if sku == "C15127":
        attrs["JLCPCB Part Class"] = "Basic Part"
    value = target.get("passiveValue")
    if value:
        if library.get("Value") not in (None, "", value):
            raise ValueError("passive value mismatch " + sku)
        attrs.update(Name="={Value}", Value=value)
    return attrs


def reconcile(path: Path, current: dict) -> bytes:
    """Apply only exact SKU identity fields. Never change nets, symbols, pads, poses or rules."""
    schematic = path.suffix == ".esch2"
    if not schematic and path.suffix != ".epcb2":
        raise ValueError("expected a native schematic or PCB")
    doc = "SCH_PAGE" if schematic else "PCB"
    records = effective_records(path, doc)
    devices = {b["parentId"]: b["value"] for h, b in records
               if h["type"] == "ATTR" and b["key"] == "Device"}
    parts = {h["id"] for h, b in records if h["type"] == "COMPONENT"}
    edits, output = {}, []
    for raw in path.read_bytes().splitlines(keepends=True):
        head, body = parse_record(raw.decode("utf-8").rstrip("\r\n"))
        kind = head["type"]
        if kind == "DOCHEAD":
            owner, uid = body["docType"], body["uuid"]
        if body and owner == "DEVICE" and kind == "META":
            fields = body["attributes"]
            sku = fields.get("Supplier Part")
            if sku and sku in current:
                edits[uid] = device_template(sku, fields, current)
                fields.update(edits[uid])
        elif body and owner == doc and kind == "ATTR" and body.get("parentId") in parts:
            parent = body["parentId"]
            updates = edits.get(devices.get(parent), {})
            key = body["key"]
            if key in updates:
                body["value"] = updates[key]
        elif body and owner == doc and kind == "COMPONENT" and not schematic:
            for key, value in edits.get(devices.get(head["id"]), {}).items():
                if key in body["attrs"]:
                    body["attrs"][key] = value
        else:
            output.append(raw)
            continue
        output.append((_dump(head) + "||" + _dump(body) + "|\n").encode("utf-8"))
    if not edits:
        raise ValueError("no matching embedded devices")
    return b"".join(output)


def align_channels(path, netlist):
    """Bind native sheet channel numbering only after proving ID, part and pad equality."""
    import re
    from tools.eda_boundary.native_netlists import pcb_identity
    from tools.eda_boundary.native_records import stream

    uid, = [v["uuid"] for h, v in stream(path)
            if h["type"] == "DOCHEAD" and v.get("docType") == "PCB"]
    actual = pcb_identity(path, uid)
    if actual.keys() != netlist.keys():
        raise ValueError("incomplete board")
    updates, changes = {}, {}
    for ref, (fields, nets, _) in actual.items():
        sch = netlist[ref]["props"]
        if (any(sch[k] != fields[k] for k in ("Unique ID", "Device", "Footprint", "Supplier Part"))
                or {k: v["net"] for k, v in netlist[ref]["pinInfoMap"].items()} != nets):
            raise ValueError("different device or connectivity " + ref)
        channel = sch["Channel ID"]
        if not re.fullmatch(r"[$][1-4]I[1-9][0-9]*", channel):
            raise ValueError("unexpected channel")
        updates[fields["Unique ID"]] = channel
        if fields["Channel ID"] != channel:
            changes[ref] = [fields["Channel ID"], channel]
    if len(set(updates.values())) != len(actual):
        raise ValueError("ambiguous channels")
    out = []
    for raw in path.read_bytes().splitlines(keepends=True):
        h, v = parse_record(raw.decode("utf-8").rstrip())
        if h["type"] == "DOCHEAD":
            owner = v["docType"]
        if owner == "PCB" and h["type"] == "COMPONENT" and v:
            attrs = v["attrs"]
            target = updates[attrs["Unique ID"]]
            if attrs["Channel ID"] != target:
                attrs["Channel ID"] = target
                raw = (_dump(h) + "||" + _dump(v) + "|\n").encode("utf-8")
        out.append(raw)
    return b"".join(out), changes
