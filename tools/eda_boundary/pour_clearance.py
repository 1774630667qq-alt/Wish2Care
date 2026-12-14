"""Measure the two actual EasyEDA 4.1.126 GND pours against non-GND copper.

POURED stores its contours in units of ten mil. The enclosing POUR and all
pad, track and via coordinates use mil. Treat a 4 mil dilation of the fill
as a conservative allowance and account for spoke widths separately.
"""
from __future__ import annotations

import json
import math

from shapely.geometry import LineString, MultiLineString, MultiPolygon, Point, Polygon, box

from tools.eda_boundary.native_records import effective_records
from wish2care.pcb_projection import _pads, project_pcb

_SAGITTA = 0.0003
_PRECISION = 0.0001
_FILL_MARGIN = 4.0


def _path(raw):
    """Tessellate signed circular arcs with a bounded chord error in mil."""
    points = [(raw[0] * 10, raw[1] * 10)]
    i = 2
    while i < len(raw):
        op = raw[i]
        if op not in ("L", "ARC"):
            raise ValueError("unexpected pour command")
        i += 1
        while i < len(raw) and not isinstance(raw[i], str):
            if op == "ARC":
                angle = math.radians(raw[i])
                i += 1
            x, y = raw[i] * 10, raw[i + 1] * 10
            i += 2
            if op == "ARC":
                u, v = points[-1]
                if not 0 < abs(angle) < math.tau or (u, v) == (x, y):
                    raise ValueError("invalid pour arc")
                tangent = math.tan(angle / 2)
                cx = (x + u - (y - v) / tangent) / 2
                cy = (y + v + (x - u) / tangent) / 2
                radius = math.hypot(u - cx, v - cy)
                start = math.atan2(v - cy, u - cx)
                step = 2 * math.acos(1 - min(0.5, _SAGITTA / radius))
                count = math.ceil(abs(angle) / step)
                if count > 10000:
                    raise ValueError("unbounded arc size")
                for k in range(1, count):
                    t = start + k * angle / count
                    points.append((cx + radius * math.cos(t), cy + radius * math.sin(t)))
            points.append((x, y))
    return points


def _copper(items):
    bodies, spokes = [], []
    for item in items:
        paths = [_path(raw) for raw in item["path"]]
        if item["fill"] is True and item["strokeWidth"] == 0:
            if not paths or any(math.dist(r[0], r[-1]) > 1e-6 for r in paths):
                raise ValueError("open fill contour")
            rings = [Polygon(r[:-1]).exterior for r in paths]
            outer, = [r for r in rings if not r.is_ccw]
            bodies.append(Polygon(outer, [r for r in rings if r.is_ccw]))
        elif item["fill"] is False and item["strokeWidth"] == 1:
            spokes.extend(paths)
        else:
            raise ValueError("unsupported fill or spoke width")
    fill = MultiPolygon(bodies)
    thermal = MultiLineString(spokes)
    if fill.is_empty or not fill.is_valid or not thermal.is_valid:
        raise ValueError("invalid pours")
    return fill, thermal


def _obstacles(path, rows):
    """Yield center geometries and analytic radii, retaining raw pad dimensions."""
    for h, v in rows:
        if v.get("netName") == "GND":
            continue
        if h["type"] == "LINE" and v["layerId"] in (1, 2):
            line = LineString([(v["startX"], v["startY"]), (v["endX"], v["endY"])])
            yield v["layerId"], line, v["width"]/2, h["id"], v["netName"]
        elif h["type"] == "VIA":
            yield 12, Point(v["centerX"], v["centerY"]), v["viaDiameter"]/2, h["id"], v["netName"]
    _, libs, names = _pads(path)
    if len(set(names.values())) != len(names):
        raise ValueError("ambiguous footprint")
    footprints = {name: libs[uid] for uid, name in names.items()}
    for part in project_pcb(path)["components"]:
        for pad in part["pads"]:
            if pad["net"] == "GND":
                continue
            item = footprints[part["footprint"]][pad["native_id"].removeprefix(part["native_id"])]
            shape = item["defaultPad"]
            w, h = shape["width"]/2, shape["height"]/2
            if (part["rotation"] + item["padAngle"]) % 180:
                w, h = h, w
            x, y = pad["world_mil"]
            if pad["type"] == "RECT":
                geom, radius = box(x-w, y-h, x+w, y+h), 0
            elif pad["type"] == "OVAL":
                radius = min(w, h)
                dx, dy = w-radius, h-radius
                geom = LineString([(x-dx, y-dy), (x+dx, y+dy)]) if dx or dy else Point(x, y)
            else:
                raise ValueError("unknown pad geometry")
            yield item["layerId"], geom, radius, pad["native_id"], pad["net"]


def measure_pours(path):
    rows = effective_records(path, "PCB")
    layers = {h["id"]: v["layerId"] for h, v in rows if h["type"] == "POUR" and v["netName"] == "GND"}
    if sorted(layers.values()) != [1, 2]:
        raise ValueError("expected one GND pour on each side")
    obstacles = list(_obstacles(path, rows))
    measurements = {}
    for header, value in rows:
        if header["type"] != "POURED":
            continue
        kind, uid = json.loads(header["id"])
        layer = layers[uid]
        if kind != "POURED" or layer in measurements:
            raise ValueError("unexpected poured result")
        body, spokes = _copper(value["pourFill"])
        gaps = []
        for side, geom, radius, ident, net in obstacles:
            if side not in (layer, 12):
                continue
            gap = body.distance(geom) - _FILL_MARGIN
            if not spokes.is_empty:
                gap = min(gap, spokes.distance(geom) - 5.0)
            gap -= radius + _SAGITTA + _PRECISION
            if not math.isfinite(gap):
                raise ValueError("invalid clearance")
            gaps.append((gap, ident, net))
        lower, ident, net = min(gaps)
        measurements[layer] = dict(lower_mil=lower, closest=ident, net=net, checked=len(gaps),
                                   islands=len(body.geoms), spokes=len(spokes.geoms))
    if set(measurements) != {1, 2}:
        raise ValueError("missing actual copper")
    return dict(ok=all(m["lower_mil"] >= 6 for m in measurements.values()), layers=measurements,
                fill_margin_mil=_FILL_MARGIN, numerical_allowance_mil=_SAGITTA + _PRECISION)
