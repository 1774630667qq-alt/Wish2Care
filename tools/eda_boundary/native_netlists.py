"""Compare captured JLCEDA Pro netlist strings to exact board and sheet sources.

Purely offline. No CLI, GUI, ECO, copper rebuild or import is performed here.
The local 4.1.126 PCB call returns a *project-wide list of JSON strings*; do
not infer the board from the active tab, list index, item count or file title.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

from tools.eda_boundary.native_records import stream, effective_records
from tools.eda_boundary.verify_schematic_geometry import scan_page
from wish2care.audit.firmware_ast import parse_firmware
from wish2care.catalog import CATALOG
from wish2care.families.care_mesh_pro import build_care_mesh_pro
from wish2care.pcb_projection import _pads
from wish2care.z3_architect import PCB_GPIO, gpio_to_symbol_pin, solve_family_architecture


def _check(condition, label):
    if not condition:
        raise ValueError(label)


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        _check(key not in obj, f"duplicate JSON field: {key}")
        obj[key] = value
    return obj


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def _as_refs(net):
    refs = {}
    for uid, item in net["components"].items():
        fields = item["props"]
        ref = fields["Designator"]
        _check(ref and ref not in refs and fields["Unique ID"] == uid, "missing/duplicate ref or wrong ID")
        _check(item["pinInfoMap"] and isinstance(item["pinInfoMap"], dict), f"{ref} empty pins")
        for pin, info in item["pinInfoMap"].items():
            _check(str(info["number"]) == pin and isinstance(info["net"], str), f"{ref}: malformed pin")
        refs[ref] = item
    return refs


def decode_netlists(data):
    """Retain hashes of raw UTF-8 before parsing; reject empty/duplicate/untyped members."""
    rows = [data] if isinstance(data, str) else data
    _check(isinstance(rows, list) and 1 <= len(rows) <= 3, "expected one string or up to three members")
    result, seen = [], set()
    for row in rows:
        _check(isinstance(row, str) and 0 < len(row) < 5_000_000, "invalid netlist size or type")
        digest = _hash(row.encode("utf-8"))
        _check(digest not in seen, "duplicate netlist member")
        seen.add(digest)
        item = json.loads(row, object_pairs_hook=_unique)
        _check(item.get("version") == "2.0.0" and isinstance(item.get("projectId"), str)
               and item["projectId"] and isinstance(item.get("components"), dict)
               and item["components"], "empty or incompatible native netlist")
        result.append((digest, item["projectId"], _as_refs(item)))
    return result


def pcb_identity(source, doc):
    """Version-effective PAD_NET against the embedded pad-number domain (including NCs)."""
    heads, lib, owner = [], {}, None
    for header, body in stream(source):
        if header["type"] == "DOCHEAD":
            owner = (body["docType"], body["uuid"])
            if owner[0] == "PCB":
                heads.append(owner[1])
        elif header["type"] == "META" and owner and owner[0] == "DEVICE":
            lib[owner[1]] = body["attributes"]
    _check(heads == [doc], "PCB DOCHEAD does not match eprj3")
    devices, footprints, _ = _pads(source)
    attrs, parts, assigned = defaultdict(dict), {}, {}
    for header, body in effective_records(source, "PCB"):
        kind = header["type"]
        if kind == "COMPONENT":
            parts[header["id"]] = body["attrs"]
        elif kind == "ATTR":
            attrs[body["parentId"]][body["key"]] = body.get("value")
        elif kind == "PAD_NET":
            tag, part, num, pad = json.loads(header["id"])
            _check(tag == "PAD_NET" and (part, pad) not in assigned, "ambiguous PAD_NET")
            assigned[part, pad] = (str(num), body.get("padNet") or "")
    refs, observed = {}, set()
    for part, fields in parts.items():
        fields = {**fields, **attrs[part]}
        ref = fields["Designator"]
        _check(ref and ref not in refs, "duplicate PCB designator")
        device = fields["Device"]
        fields["Footprint"] = fields.get("Footprint") or devices[device]
        fields["Supplier Part"] = fields.get("Supplier Part") or lib[device]["Supplier Part"]
        pads, nets = defaultdict(list), {}
        for pad, geometry in footprints[fields["Footprint"]].items():
            num = str(geometry["num"])
            key = (part, pad)
            pin, net = assigned.get(key, (num, ""))
            _check(pin == num and nets.get(pin, net) == net, f"{ref}.{num} conflicting labels")
            nets[num] = net
            observed.add(key)
            pads[num].append({"id": pad, "x_mil": geometry["centerX"], "y_mil": geometry["centerY"],
                              "net": net})
        _check(nets, f"{ref}: absent physical pads")
        refs[ref] = fields, nets, pads
    _check(assigned.keys() <= observed, "orphaned PAD_NET")
    return refs


def _pinset(refs):
    return {f"{ref}.{key}": info["net"] for ref, item in refs.items()
            for key, info in item["pinInfoMap"].items() if info["net"]}


def _match_pcb(live, physical):
    for ref, (fields, pins, _) in physical.items():
        props = live[ref]["props"]
        for key in ("Unique ID", "Channel ID", "Footprint", "Device", "Supplier Part"):
            _check(fields.get(key) and fields[key] == props.get(key), f"{ref}: PCB {key} mismatch")
        nets = {pin: p["net"] for pin, p in live[ref]["pinInfoMap"].items()}
        _check(nets == pins, f"{ref}: pad-number or pad-net mismatch")


def compare(staging: Path, board_header_root: Path, pcb_data, schematic_by_page) -> dict:
    """Report discrepancies, never hide them by assigning a new net or rewriting a pad."""
    descriptor, = staging.glob("*.eprj3")
    profile = json.loads(descriptor.read_bytes())["profile"]
    by_doc = {uid: pcb_identity(staging / "pcb" / (row["title"] + ".epcb2"), uid)
              for uid, row in profile["pcbs"].items()}
    drawings, projects = {}, set()
    for sha, project, actual in decode_netlists(pcb_data):
        hits = [key for key, refs in by_doc.items() if set(refs) == set(actual)]
        _check(len(hits) == 1 and hits[0] not in drawings, "no unique unmatched PCB")
        doc = hits[0]
        _match_pcb(actual, by_doc[doc])
        drawings[doc] = sha, actual
        projects.add(project)
    _check(len(drawings) == len(by_doc) == 3 and len(projects) == 1, "incomplete PCB coverage")
    family = {b.name: b for b in build_care_mesh_pro().boards}
    solved = solve_family_architecture()
    result = {}
    for page_id, text in schematic_by_page.items():
        sheet = profile["sheets"][page_id]
        parent = profile["schematics"][sheet["schematic_uuid"]]
        name = profile["boards"][parent["board"]]["title"]
        doc, = [key for key, obj in profile["pcbs"].items() if obj["board"] == parent["board"]]
        _check(name not in result, "duplicate schematic board")
        (sch_sha, project, items), = decode_netlists(text)
        pcb_sha, physical = drawings[doc]
        _check(project in projects and set(items) == set(physical), f"{name}: project or ref mismatched")
        folder = staging / "sch" / parent["name"]
        actual_pins, actual_refs = {}, {}
        for sid, info in profile["sheets"].items():
            if info["schematic_uuid"] != sheet["schematic_uuid"]:
                continue
            path = folder / (info["title"] + ".esch2")
            headers = [row["uuid"] for h, row in stream(path)
                       if h["type"] == "DOCHEAD" and row.get("docType") == "SCH_PAGE"]
            _check(headers == [sid], "sheet mismatch")
            geo = scan_page(path)
            _check(not geo["errors"] and not (actual_refs.keys() & geo["refs"].keys()),
                   "unresolved or duplicated schematic")
            actual_refs.update(geo["refs"])
            actual_pins.update(geo["endpoints"])
        ir = family[name]
        ir_refs = {c.ref: CATALOG[c.catalog_id]["lcsc_id"] for c in ir.components}
        ir_pins = {pin: net.name for net in ir.nets for pin in net.pins}
        sch_pins, pcb_pins = _pinset(items), _pinset(physical)
        _check(actual_refs == ir_refs == {r: a["props"]["Supplier Part"] for r, a in items.items()}
               and actual_pins == ir_pins == sch_pins, f"{name}: schematic/IR mismatch")
        changed_parts, changed_signals, prop_diffs = {}, {}, Counter()
        for ref, part in items.items():
            pcb, sch = physical[ref]["props"], part["props"]
            _check(part["pinInfoMap"].keys() == physical[ref]["pinInfoMap"].keys(),
                   f"{name}/{ref}: pin domain changed")
            for key in sorted(set(sch) | set(pcb)):
                if (sch.get(key) or "") != (pcb.get(key) or ""):
                    prop_diffs[key] += 1
            if pcb["Supplier Part"] != sch["Supplier Part"]:
                attrs = ("Supplier Part", "Manufacturer Part", "Value", "Device", "Footprint")
                changed_parts[ref] = {k: {"pcb": pcb.get(k), "sch": sch.get(k)} for k in attrs}
                changed_parts[ref]["pins"] = {k: v["net"] for k, v in part["pinInfoMap"].items()}
            for number, info in part["pinInfoMap"].items():
                before = physical[ref]["pinInfoMap"][number]["net"]
                if before != info["net"]:
                    changed_signals[f"{ref}.{number}"] = {
                        "pcb": before, "sch": info["net"], "physical_pads": by_doc[doc][ref][2][number]}
        chip, = [r for r, obj in items.items() if obj["props"]["Supplier Part"] == "C328062"]
        cfg = board_header_root / name.lower().replace("-", "_") / "src/board_pins.h"
        firmware = {role[4:]: val for role, val in parse_firmware(cfg)["pin_macros"].items()
                    if role.startswith("PIN_")}
        _check(solved[name]["status"] == "sat" and solved[name]["assignments"] == firmware == PCB_GPIO[name],
               "firmware header differs from Z3 pin assignments")
        for pin, gpio in firmware.items():
            key = chip + "." + gpio_to_symbol_pin(gpio)
            _check(sch_pins[key] == pcb_pins[key] == pin, f"GPIO contract changed at {key}")
        result[name] = {
            "source_schematic": sheet["schematic_uuid"], "focused_page": page_id, "pcb_uuid": doc,
            "pcb_sha256": pcb_sha, "schematic_sha256": sch_sha, "refs": len(items),
            "physical_endpoints": len(pcb_pins), "drawing_endpoints": len(sch_pins),
            "gpio_headers_verified": len(firmware), "gpio_header_sha256": _hash(cfg.read_bytes()),
            "cross_checked": ["board UUID", "ref", "unique ID", "channel ID vs PCB", "embedded device",
                              "footprint", "physical pad number/net", "SCH pin walk", "source IR", "firmware"],
            "endpoint_delta": changed_signals, "device_delta": changed_parts,
            "native_attribute_differences": dict(prop_diffs),
            "parity": not changed_signals and not changed_parts,
        }
    _check(len(result) == 3 and sum(d["gpio_headers_verified"] for d in result.values()) == 40,
           "incomplete coverage")
    return result
