"""Inverse PANEL-3 sheet mapping and glyph readback; this never qualifies production."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from math import hypot, isfinite
from pathlib import Path

from tools.eda_boundary.native_records import effective_records
from tools.eda_boundary.panel_geometry import LABELS, PITCH_MM, review_panel

# Independent decimal offset in PANEL units. Sheet 200 x 300, die 85 x 60.
OX = 226.378    # 57.5 mm
OY = 472.441    # 120 mm
IDENTITY = [1, 0, 0, 0, 1, 0]


def _check(valid, reason):
    if not valid:
        raise ValueError(reason)


def _inverse_path(tokens):
    p = list(tokens)
    _check(len(p) >= 5 and p[-1] == "Z", "undeclared panel path")
    pairs = [0]
    i = 2
    while i < len(p)-1:
        if p[i] == "A":
            _check(p[i+1] > 0 and p[i+2] == p[i+1] and p[i+3] == 0 and
                   p[i+4] in (0, 1) and p[i+5] in (0, 1), "bad arc")
            pairs.append(i+6)
            p[i+5] ^= 1
            i += 8
        elif p[i] == "L":
            pairs.append(i+1)
            i += 3
        else:
            raise ValueError("unexpected path command")
    _check(i == len(p)-1, "open path")
    for i in pairs:
        x, y = p[i:i+2]
        _check(all(type(v) in (float,int) and isfinite(v) for v in [x,y]) and
               56 < x*PITCH_MM < 144 and 119 < -y*PITCH_MM < 181, "off material or wrong Y")
        p[i:i+2] = [round(x-OX, 3), round(-y-OY, 3)]
    return p


def _outline(tokens):
    _check(len(tokens) >= 11 and (len(tokens)-2) % 3 == 0 and
           all(t == "L" for t in tokens[2::3]), "unsupported font command")
    a, b = tokens[0::3], tokens[1::3]
    _check(len(a) == len(b) and all(type(n) in (float,int) and isfinite(n) for n in a+b)
           and (a[0], b[0]) == (a[-1], b[-1]) and len(set(zip(a,b))) >= 3, "open font loop")
    return list(zip(a,b))


def logical_rows(inputs):
    """Return physical mm/0.254 die-space of the known material layout only."""
    rows = deepcopy(inputs)
    paper, = [b for h,b in rows if h["type"] == "CANVAS"]
    _check((paper["width"], paper["height"], paper["orderWidth"], paper["orderHeight"]) ==
           ("200mm", "300mm", "85mm", "60mm") and
           paper["originX"] == paper["originY"] == 0, "unknown die or material")
    paper.update(width="85mm", height="60mm")
    shape_names, labels = set(), set()
    for h, b in rows:
        if h["type"] == "POLY":
            _check(b["matrix"] == IDENTITY and b["name"] not in shape_names, "unknown panel affine")
            b["ploys"] = [_inverse_path(p) for p in b["ploys"]]
            shape_names.add(b["name"])
        if h["type"] == "STRING":
            m = b["matrix"]
            _check(b["value"] == LABELS[b["name"]] and b["name"] not in labels and
                   b["fontFamily"] == "Noto Sans SC" and b["path"] and b["layer"] == 1 and
                   b["align"] == "CENTER_MIDDLE" and b["visible"] and b["valid"] and
                   b["opacity"] == 1 and b["rotation"] == 0 and not b["strokes"] and
                   m[:2] == [1,0] and m[3:5] == [0,1] and len(m) == 6,
                   "text missing, altered or hidden")
            labels.add(b["name"])
            # A stored affine translation Ty becomes -Ty in SVG screen space.
            m[2] = round(m[2]-OX,3)
            m[5] = round(m[5]-OY,3)
            for p in b["path"]:
                _outline(p)
    _check(len(shape_names) == 23 and labels == set(LABELS), "an object was lost")
    return rows


def _caption_box(b):
    from shapely.geometry import Polygon
    paths = [_outline(path) for path in b["path"]]
    _check(all(Polygon(p).is_valid and not Polygon(p).is_empty for p in paths), "broken font path")
    x, y = zip(*(p for path in paths for p in path))
    _check(abs(max(x)+min(x)) <= 0.000011 and abs(max(y)+min(y)) <= 0.000011,
           "text path is not centered")
    ox, oy = b["matrix"][2], b["matrix"][5]
    return [(ox+min(x))*PITCH_MM, (oy-max(y))*PITCH_MM,
            (ox+max(x))*PITCH_MM, (oy-min(y))*PITCH_MM]


def verify_sheet(original: Path, updated: Path, pcb: Path, font_source: Path, font_sha: str):
    """Verify raw and physical transforms, unchanged CAD semantics and readable print bounds."""
    from shapely.geometry import Point, box
    from eda_adapter.native_panel_sheet import _project
    reference = review_panel(original, pcb)
    before = effective_records(original, "PANEL")
    raw = effective_records(updated, "PANEL")
    out = logical_rows(raw)
    _check(len(before) == len(raw) == len(updated.read_bytes().splitlines()) == 42,
           "unexpected panel inventory")
    payload = font_source.read_bytes()
    _check(sha256(payload).hexdigest() == font_sha, "not the approved typeface proof")
    fonts = json.loads(payload)
    boxes, loops, checksum = {}, Counter(), {}
    for (h,b), (ih,ib) in zip(before,out):
        _check(h == ih, "changed entity or ticket")
        if h["type"] == "STRING":
            name = b["name"]
            run = fonts["runs"][name]
            _check(run["id"] == h["id"] and run["text"] == ib["value"] and
                   _project(run) == ib["path"], "glyph proof mismatch")
            boxes[name] = _caption_box(ib)
            loops[name] = len(ib["path"])
            checksum[name] = sha256(json.dumps(ib["path"], separators=(",",":")).encode()).hexdigest()
            ib["fontFamily"] = b["fontFamily"]
            ib["path"] = []
        _check(ib == b, "not an exact inverse: " + str(h.get("id")))
    anchors = {k:b[:2] for k,b in reference["circles_mm"].items() if
               k.startswith(("M3_HOLE_", "LED", "BZ1_SOUND_")) or k == "ACK_BUN"}
    _check(len(anchors) == 14, "missing registration check")
    notices = reference["circles_mm"]
    barriers = [(k, Point(x,y), d/2) for k,(x,y,d) in notices.items()
                if k.startswith(("M3_HOLE_","BZ1_SOUND_")) or k in
                ("ACK_GUIDE_RING","SAFE_RING","ALERT_RING")]
    margins = []
    for name, dims in boxes.items():
        x,y,x2,y2 = dims
        _check(0 < x < x2 < 85 and 0 < y < y2 < 60 and y2-y >= 1.65, "unreadable or outside die")
        poly = box(*dims)
        margins.extend(poly.distance(box(*bounds)) for k,bounds in boxes.items() if k != name)
        for k,pt,r in barriers:
            if k == "ACK_GUIDE_RING" and name == "Acknowledge":
                _check(max(hypot(a-43, b-30) for a,b in poly.exterior.coords) < 6.8, "ACK clipped")
            else:
                margins.append(poly.distance(pt) - r)
    _check(min(margins) >= 0.3, "caption conflict")
    # Treat each observed 17.5 mm material registration corner as a 20 mm square.
    # Include a conservative half-stroke for all poly elements and rounding.
    half_width = max(item["strokeWidth"]*PITCH_MM/2 for h,item in raw if h["type"] == "POLY")
    ox, oy = OX * PITCH_MM, OY * PITCH_MM
    clearance = min(ox, 200-ox-85, oy, 300-oy-60) - 20 - half_width - 0.001
    _check(clearance > 37, "inside a material registration area")
    return {"board_alignment":reference["center_comparison"], "measured_registration_mm":anchors,
            "contour_sha256":checksum,"glyph_loops":dict(loops), "die_mm":[85,60],"sheet_mm":[200,300],
            "die_offset_mm":[OX*PITCH_MM, OY*PITCH_MM],
            "rectangular_keepout_corner_test_mm":20, "corner_clearance_lower_bound_mm":clearance,
            "minimum_inter_text_or_aperture_gap_mm":min(margins), "text_bounds_mm":boxes,
            "editor_native":False,"physical_measurement":False,"release":False}
