"""Read the physical 4.1 PCB snapshot, including unconnected footprint pads."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
import json
from pathlib import Path
import re

from shapely.geometry import Polygon

from tools.eda_boundary.native_records import stream
from ..catalog import CATALOG
from ..pcb_projection import _path
from .contracts import ExternalLoadContract
from .modules import _ELIB
from .native_contracts import bind_connectors

# Catalog aliases for use cases (e.g. water detector) do not identify a part.
_PHYSICAL = {"C146125": "conn_xh_2p", "C146127": "conn_xh_4p", "C167321": "usb_c_16p",
             "C255327": "buzzer_2k7_smd", "C77361": "temp_hum_sht30"}
CATALOG_TO_LCSC = {key: item["lcsc_id"] for key, item in CATALOG.items() if item.get("lcsc_id")}
# The v3 BOM includes parts without a v2 catalog entry. Keep both identities
# for each XH size so a legacy board never appears to have a 2.50 mm header.
CATALOG_TO_LCSC.update((key, entry[0]) for key, entry in _ELIB.items())
LCSC_TO_CATALOG = {sku: _PHYSICAL.get(sku, key) for key, sku in CATALOG_TO_LCSC.items()}


@dataclass(frozen=True)
class NativeBoard:
    pcb_uuid: str
    board_uuid: str
    components: dict[str, dict]
    pad_net_records: dict[str, dict]
    keepouts: list[dict]
    pours: list[dict]
    fills: list[dict]
    tracks: list[dict]
    vias: list[dict]
    connectors: dict
    loads: dict


def _documents(path: Path) -> dict:
    """Reduce log operations before resolving references, including tombstones."""
    docs = {}
    active = None
    for head, body in stream(path):
        kind = head["type"]
        if kind == "DOCHEAD":
            doc = body["docType"], body["uuid"]
            if doc in docs:
                raise ValueError(f"duplicate document {doc}")
            active = docs[doc] = {}
        elif active is None:
            raise ValueError("missing document header")
        elif kind in {"META", "DEVICE", "ATTR", "COMPONENT", "PART", "PIN", "WIRE", "PAD_NET", "NET", "PAD", "REGION",
                      "POLY", "FILL", "POUR", "POURED", "LINE", "ARC", "CARC", "VIA", "DELETE_DOC",
                      "RULE", "RULE_SELECTOR", "CANVAS", "LAYER"}:
            key = kind, head.get("id", "")
            ticket = head["ticket"]
            if key not in active or ticket > active[key][0]:
                active[key] = ticket, body
            elif ticket == active[key][0] and body != active[key][1]:
                raise ValueError(f"conflicting native operations {key}")
    result = {}
    for doc, ops in docs.items():
        rows = defaultdict(dict)
        for (kind, ident), (_, body) in ops.items():
            if body is not None:
                rows[kind][ident] = body
        if not any(op["isDelete"] for op in rows["DELETE_DOC"].values()):
            result[doc] = rows
    return result


def _record_key(ident: str, kind: str, length: int) -> list:
    tokens = json.loads(ident)
    if not isinstance(tokens, list) or len(tokens) != length or tokens[0] != kind:
        raise ValueError(f"malformed {kind} identity {ident}")
    return tokens[1:]


def _parts(rows, documents):
    attrs = defaultdict(dict)
    for row in rows["ATTR"].values():
        fields = attrs[row["parentId"]]
        key, value = row["key"], row["value"]
        if fields.setdefault(key, value) != value:
            raise ValueError(f"conflicting {key} attributes")
    parts = {}
    for ident, row in rows["COMPONENT"].items():
        fields = attrs[ident]
        ref = fields["Designator"]
        if not ref or ref in parts:
            raise ValueError(f"empty or ambiguous designator {ref}")
        inline = row["attrs"]
        label = inline.get("DeviceName", {})
        descriptor = json.loads(label) if isinstance(label, str) else label
        references = {v for v in (fields.get("Device"), inline.get("Device"), descriptor.get("uuid")) if v}
        if len(references) != 1:
            raise ValueError(f"{ref}: missing or conflicting Device")
        uid, = references
        meta, = documents["DEVICE", uid]["META"].values()
        device = meta["attributes"]
        sku = device["Supplier Part"]
        suffix = re.search(r"[_-](C\d+)$", descriptor.get("name", ""))
        if any(v and v != sku for v in (fields.get("Supplier Part"), inline.get("Supplier Part"),
                                        suffix and suffix[1])):
            raise ValueError(f"{ref}: conflicting supplier parts")
        catalog_id = LCSC_TO_CATALOG[sku]
        footprint = fields.get("Footprint") or device["Footprint"]
        pads = documents["FOOTPRINT", footprint]["PAD"]
        if not pads or set(row["pinSwapInfo"]) != {ident + pad for pad in pads}:
            raise ValueError(f"{ref}: footprint pad set mismatch")
        parts[ref] = {"id": ident, "ref": ref, "lcsc_id": sku, "catalog_id": catalog_id,
                      "device_uuid": uid, "footprint_uuid": footprint, "device_name": device.get("Manufacturer Part"),
                      "value": fields.get("Value") or device.get("Value"), "layer": row["layerId"], "angle": row["angle"],
                      "x_mm": row["x"] * 0.0254, "y_mm": row["y"] * 0.0254, "pin_nets": {}}
    return parts


def _bind_pads(rows, documents, parts):
    nets = {_record_key(i, "NET", 2)[0] for i in rows["NET"]}
    expected = {(part["id"], pad_id): (part, str(pad["num"])) for part in parts.values()
                for pad_id, pad in documents["FOOTPRINT", part["footprint_uuid"]]["PAD"].items()}
    records = {}
    for ident, row in rows["PAD_NET"].items():
        component, pin, pad = _record_key(ident, "PAD_NET", 4)
        if (component, pad) not in expected:
            raise ValueError(f"unexpected or duplicate PAD_NET {ident}")
        part, number = expected.pop((component, pad))
        net = row["padNet"]
        # The empty NC value is a sentinel, not a routed NET. Retain each
        # physical land even when its printed pin number is shared.
        if (number != pin or not isinstance(net, str) or (net and net not in nets)
                or part["pin_nets"].setdefault(pin, net) != net):
            raise ValueError(f"invalid or conflicting PAD_NET {ident}")
        records[ident] = {"ref": part["ref"], "component_id": component, "pin": pin, "pad_id": pad, "net": net}
    if expected or not records:
        raise ValueError(f"missing PAD_NET records: {len(expected)}")
    return records


def _polygon(ident, row):
    contours = _path(row["path"])
    if not isinstance(contours[0], list):
        contours = [contours]
    rings = []
    for contour in contours:
        coordinates = [n for n in contour if n not in ("L", "Z")]
        if not all(isinstance(n, (int, float)) for n in coordinates) or len(coordinates) < 6:
            raise ValueError(f"unsupported PCB polygon {ident}")
        rings.append(list(zip(coordinates[::2], coordinates[1::2])))
    shape = Polygon(rings[0], rings[1:])
    if not shape.is_valid or shape.area <= 0:
        raise ValueError(f"invalid PCB polygon {ident}")
    return {"id": ident, "layer": row["layerId"], "polygon": rings[0], "holes": rings[1:],
            "net": row.get("netName"), "path": row["path"]}


def parse_native_epcb2(path: str | Path) -> NativeBoard:
    """Resolve device, footprint and board identities from one saved 4.1 board."""
    return board_from_documents(_documents(Path(path)))


def board_from_documents(documents: dict) -> NativeBoard:
    """Project an already reduced log when consumers also need its library records."""
    (pcb_uuid, rows), = [(uid, rows) for (kind, uid), rows in documents.items() if kind == "PCB"]
    meta, = rows["META"].values()
    parts = _parts(rows, documents)
    records = _bind_pads(rows, documents, parts)
    keepouts = []
    for ident, row in rows["REGION"].items():
        if row.get("regionType") == "PROHIBIT":
            keepouts.append(dict(_polygon(ident, row), prohibit=row["prohibitType"], locked=row["locked"]))
    for ident, row in rows["POLY"].items():
        if row.get("polyType") == "KEEPOUT":
            keepouts.append(_polygon(ident, row))
    # 4.1 stores solved copper separately. Retain its native arcs and islands
    # verbatim; only the design contours above are projected to mm.
    solved = {_record_key(i, "POURED", 2)[0]: row["pourFill"] for i, row in rows["POURED"].items()}
    pours = [dict(_polygon(i, row), pour_fill=solved.pop(i)) for i, row in rows["POUR"].items()]
    if solved or any(not region["pour_fill"] for region in pours):
        raise ValueError("missing or orphaned POURED copper")
    fills = [dict(row, id=i) for i, row in rows["FILL"].items()]
    for fill in fills:
        if fill["layerId"] in (1, 2):
            fill.update(_polygon(fill["id"], fill))
    tracks = [dict(row, id=i) for i, row in rows["LINE"].items() if row["layerId"] in (1, 2)]
    vias = [dict(row, id=i) for i, row in rows["VIA"].items()]
    connectors, loads = bind_connectors(parts, meta["board"])
    # Only the new five-pole harness specifies the switched Rd-03L_V2.
    # Preserve the actual connector wiring, including its two NC UART pins.
    for ref, connector in connectors.items():
        if parts[ref]["lcsc_id"] == "C146128" and "RADAR_OUT" in connector.signal_nets:
            loads[ref] = replace(ExternalLoadContract.radar_rd_03l_v2(ref), connector=connector,
                                 supply_net=connector.supply_net, return_net=connector.return_net)
    return NativeBoard(pcb_uuid, meta["board"], parts, records, keepouts, pours, fills, tracks, vias, connectors, loads)
