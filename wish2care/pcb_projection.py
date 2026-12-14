"""Native 4.1 PCB geometry, in mm, for the viewer and release audits."""
from __future__ import annotations

from collections import defaultdict
import json
from math import radians, cos, sin, isfinite, hypot, atan2, degrees
from pathlib import Path

from tools.eda_boundary.native_records import effective_records, spacing_mil, stream
from .audit.epcb_parser import parse_epcb2

MIL = 0.0254


def _pt(x, y):
    return [round(float(x) * MIL, 4), round(float(y) * MIL, 4)]


def _path(raw):
    """Scale measured PCB path forms, not already-serialized panel SVG flags."""
    if not isinstance(raw, list) or not raw:
        raise ValueError("missing PCB path")
    if isinstance(raw[0], list):
        if not all(isinstance(p, list) and p and not isinstance(p[0], list) for p in raw):
            raise ValueError("malformed PCB contour")
        return [_path(p) for p in raw]
    if raw[0] == "CIRCLE":
        if len(raw) != 4 or not all(type(n) in (float, int) and isfinite(n) for n in raw[1:]) or raw[3] <= 0:
            raise ValueError("invalid circular aperture")
        return ["CIRCLE", *_pt(*raw[1:3]), round(raw[3] * MIL, 4)]
    points = 0
    result = []
    for i, v in enumerate(raw):
        if type(v) in (float, int) and isfinite(v):
            points += 1
            result.append(round(v * MIL, 4))
        elif points and not points % 2 and (
            (v == "L" and i+1 < len(raw) and type(raw[i+1]) in (int, float))
            or (v == "Z" and i == len(raw)-1)
        ):
            result.append(v)
        else:
            raise ValueError("unsupported PCB path command")
    if points < 4 or points % 2:
        raise ValueError("unpaired PCB coordinates")
    return result


def _local_dimensions(component, pad):
    # 4.1.126 top-side RECT/OVAL only. The measured shape uses padAngle in
    # footprint space; relativeAngle is not a further shape rotation. The
    # caller (or SVG group) rotates the entire local footprint exactly once.
    shape = pad["defaultPad"]
    if (component.get("layerId") != 1 or pad.get("layerId") not in (1, 12)
            or shape.get("padType") not in {"RECT", "OVAL"}
            or pad.get("relativeAngle") not in {0, 90}
            or pad.get("padAngle") not in {0, 90, 180, 270}
            or component.get("angle") not in {0, 90, 180, 270}
            or not all(type(shape.get(k)) in (int, float) and isfinite(shape[k]) and shape[k] > 0
                       for k in ("width", "height"))):
        raise ValueError("unsupported native pad transform")
    w, h = _pt(shape["width"], shape["height"])
    return (h, w) if pad["padAngle"] % 180 else (w, h)


def _bind_targets(parts, arcs):
    """Recover only unique open annuli centered on an actual signal pad.

    These are silk, not additional probe pads. 0.1 mil coordinate tessellation
    and the separately rounded pad centre contribute up to 0.142 mil.
    """
    hits = []
    for sid, raw in arcs:
        coords = [v for v in raw if type(v) in (float, int)]
        if len(coords) < 82 or raw[2] != "L" or len(raw) != len(coords) + 1:
            raise ValueError(f"{sid}: invalid target shape")
        pairs = list(zip(coords[::2], coords[1::2]))
        candidates = []
        for part in parts:
            for pad in part["pads"]:
                if not pad["net"]:
                    continue
                x, y = pad["world_mil"]
                distances = [hypot(px-x, py-y) for px, py in pairs]
                if not any(max(abs(v-r) for v in distances) <= 0.143 for r in (55, 93)):
                    continue
                angles = [degrees(atan2(py-y, px-x)) for px, py in pairs]
                steps = [(b-a) % 360 for a, b in zip(angles, angles[1:])]
                if all(4.6 < n < 5.4 for n in steps) and 199.6 < sum(steps) < 360:
                    candidates.append(pad)
        if len(candidates) != 1 or any(h["pad_id"] == candidates[0]["native_id"] for h in hits):
            raise ValueError(f"{sid}: missing or ambiguous annulus binding")
        hits.append({"id": sid, "pad_id": candidates[0]["native_id"], "net": candidates[0]["net"],
                     "path": _path(raw), "width": round(5 * MIL, 4)})
    return hits


def _pads(path):
    devices, libraries, names, active, uuid = {}, defaultdict(dict), {}, "", ""
    for h, v in stream(path):
        if h["type"] == "DOCHEAD" and v:
            active, uuid = v["docType"], v.get("uuid")
        elif active == "FOOTPRINT" and h["type"] == "META" and v:
            names[uuid] = v.get("title")
        elif active == "FOOTPRINT" and h["type"] == "PAD":
            if v is None:
                libraries[uuid].pop(h["id"], None)
            else:
                libraries[uuid][h["id"]] = v
        elif active == "DEVICE" and h["type"] == "META" and v:
            devices[uuid] = v.get("attributes", {}).get("Footprint")
    return devices, libraries, names


def project_pcb(path: Path) -> dict:
    rows = effective_records(path, "PCB")
    board = parse_epcb2(path)
    if board["errors"] or not board["components"]:
        raise ValueError(f"invalid PCB: {path.name}")
    attrs = defaultdict(dict)
    for h, v in rows:
        if h["type"] == "ATTR":
            attrs[v["parentId"]][v["key"]] = v.get("value")
    devices, libraries, names = _pads(path)
    parts, lines, vias, fills, outline, rf = [], [], [], [], [], []
    targets, legends, rf_layers = [], [], []
    for item in board["components"]:
        fields = attrs[item["id"]]
        device = fields.get("Device") or json.loads(item["attrs"]["DeviceName"])["uuid"]
        fp = fields.get("Footprint") or devices.get(device)
        pads = []
        for pad_id, row in libraries[fp].items():
            x, y = _pt(row["centerX"], row["centerY"])
            shape = row["defaultPad"]
            w, h = _local_dimensions(item, row)
            angle = radians(item["angle"])
            cx, cy = row["centerX"], row["centerY"]
            world = [round(item["x"] + cos(angle)*cx - sin(angle)*cy, 6),
                     round(item["y"] + sin(angle)*cx + cos(angle)*cy, 6)]
            record = board["pad_net_records"].get(item["id"] + ":" + pad_id, {})
            if record and str(record["pin"]) != str(row["num"]):
                raise ValueError(f"{item['ref']}: pad identity mismatch")
            pads.append({"native_id": item["id"] + pad_id, "world_mil": world, "x": x, "y": y, "w": w, "h": h, "n": str(row["num"]),
                         "net": record.get("net", ""), "type": shape["padType"]})
        if not pads:
            raise ValueError(f"{path.name}/{item['ref']}: missing native footprint pads")
        x0 = min(p["x"] - p["w"] / 2 for p in pads)
        y0 = min(p["y"] - p["h"] / 2 for p in pads)
        x1 = max(p["x"] + p["w"] / 2 for p in pads)
        y1 = max(p["y"] + p["h"] / 2 for p in pads)
        parts.append({"native_id": item["id"], "ref": item["ref"], "x": round(item["x_mm"], 4), "y": round(item["y_mm"], 4),
                      "rotation": item["angle"], "name": item["device_name"], "lcsc": item.get("lcsc_id"),
                      "footprint": names.get(fp), "box": [round(n, 4) for n in (x0, y0, x1-x0, y1-y0)], "pads": pads})
    for header, v in rows:
        kind, layer = header["type"], v.get("layerId")
        if kind == "LINE" and layer in (1, 2):
            lines.append({"a": _pt(v["startX"], v["startY"]), "b": _pt(v["endX"], v["endY"]),
                          "layer": layer, "net": v.get("netName", ""), "width": round(v["width"] * MIL, 4)})
        elif kind == "VIA":
            vias.append({"center": _pt(v["centerX"], v["centerY"]), "net": v.get("netName", ""),
                         "diameter": round(v["viaDiameter"] * MIL, 4), "hole": round(v["holeDiameter"] * MIL, 4)})
        elif kind in {"FILL", "POUR"}:
            fills.append({"kind": kind, "layer": layer, "net": v.get("netName"), "path": _path(v.get("path", []))})
        elif kind == "POLY" and layer == 3 and v.get("width") == 5 and not v.get("netName"):
            _path(v["path"])
            targets.append((header["id"], v["path"]))
        elif layer == 3 and (kind == "STRING" or (
                kind == "ATTR" and v.get("key") == "Designator" and v.get("valueVisible"))):
            if v.get("origin") == "CENTER_MIDDLE" and not v.get("mirror") and not v.get("reverse"):
                legends.append({"id": header["id"], "ref": v.get("parentId") if kind == "ATTR" else None,
                                "text": v["text"] if kind == "STRING" else v["value"],
                                "xy": _pt(v["x"], v["y"]), "angle": v.get("angle", 0),
                                "height": round(v["fontSize"] * MIL, 4)})
        elif kind == "REGION" and v.get("regionType") == "PROHIBIT":
            # 4.1 uses string EProhibitType values on each copper layer. The
            # optional "name" is not a reliable indication of function.
            required = {"COMPONENT", "VIA", "TRACK", "FILL", "COPPER"}
            if (layer in (1, 2) and v.get("locked") is True and v.get("width", 0) > 0
                    and required.issubset(v.get("prohibitType", []))):
                contour, = _path(v["path"])
                if contour[:2] != contour[-2:]:
                    raise ValueError("open keepout contour")
                rf.append(contour)
                rf_layers.append(layer)
        elif kind == "POLY" and layer == 11:
            target = rf if v.get("polyType") == "KEEPOUT" else outline
            target.append(_path(v.get("path", [])))
    default = [(header, v) for header, v in rows if header["type"] == "RULE"
               and v.get("ruleState") == "DEFAULT" and "safeSpacing" in v.get("ruleContext", {})]
    if len(default) > 1:
        raise ValueError("ambiguous active rule")
    return {"markers": _bind_targets(parts, targets), "legend": legends,
            "active_spacing_mil": min(spacing_mil(default), default=None),
            "uuid": board["pcb_uuid"], "components": parts, "lines": lines, "vias": vias,
            "fills": fills, "outlines": outline, "declared_rf": rf, "rf_layers": rf_layers,
            "min_spacing_mil": min(spacing_mil(rows), default=None)}


def pad_point(part, pad):
    if "world_mil" in pad:
        return tuple(_pt(*pad["world_mil"]))
    angle = radians(part["rotation"])
    return (round(part["x"] + cos(angle) * pad["x"] - sin(angle) * pad["y"], 4),
            round(part["y"] + sin(angle) * pad["x"] + cos(angle) * pad["y"], 4))
