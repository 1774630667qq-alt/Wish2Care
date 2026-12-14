"""Bind existing editable PANEL captions to measured normal/bold glyph contours.

The material sheet is not the finished board. Physical dimensions are in mm
relative to the die's lower left. PANEL 3.0 serializes SVG points Y-down, but
affine translations are conjugated by MIRROR_Y. Keep template entities and
their layer/material settings; change only placement and the derived path of
each actual text. Do not call this an editor save or a production preview.

References:
https://prodocs.lceda.cn/cn/format/primitives/panel/canvas/
https://prodocs.lceda.cn/cn/format/primitives/panel/poly/
https://prodocs.lceda.cn/cn/format/primitives/panel/string/
https://prodocs.lceda.cn/cn/panel/file-new-panel/
https://prodocs.lceda.cn/cn/panel/side-panel-bottom-drc/
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path

from eda_adapter.panel_synthesizer import u, _record, TEXT
from tools.eda_boundary.native_records import effective_records

MATERIAL = (200, 300)  # vendor's documented standard sheet, mm
DIE = (85, 60)
OFFSET = tuple(u((a-b)/2) for a, b in zip(MATERIAL, DIE))
BASIS = [1, 0, 0, 0, 1, 0]
TYPEFACE = "Noto Sans SC"


def _check(value, why):
    if not value:
        raise ValueError(why)


def _point(x, y, undo):
    _check(all(type(n) in (float, int) and math.isfinite(n) for n in (x, y)), "bad coordinate")
    return round(x + (-1 if undo else 1) * OFFSET[0], 3), round(-y - OFFSET[1], 3)


def _position(tokens, undo=False):
    """Only the generator's absolute M-L-A*-Z dialect. Flip arc sweeps too."""
    t = tokens.copy()
    _check(len(t) >= 5 and t[-1] == "Z", "missing contour closure")
    t[:2] = _point(*t[:2], undo)
    i = 2
    while i < len(t)-1:
        op = t[i]
        _check(op in ("L", "A"), "unknown command")
        if op == "A":
            _check(t[i+1] == t[i+2] > 0 and t[i+3] == 0 and t[i+4] in (0, 1)
                   and t[i+5] in (0, 1), "not an axis-aligned circular arc")
            t[i+5] = 1 - t[i+5]
            i += 5
        t[i+1:i+3] = _point(*t[i+1:i+3], undo)
        i += 3
    _check(i == len(t)-1, "missing final endpoint")
    return t


def _winding(p, loop):
    wind = 0
    for (x, y), (u, v) in zip(loop, loop[1:]):
        side = (u-x)*(p.y-y)-(p.x-x)*(v-y)
        if y <= p.y < v and side > 0:
            wind += 1
        elif v <= p.y < y and side < 0:
            wind -= 1
    return wind


def _nonzero(loop):
    """Preserve all winding regions in self-touching glyphs, including Noto SC's 4."""
    from shapely.geometry import LineString, Polygon
    from shapely.geometry.polygon import orient
    from shapely.ops import polygonize, unary_union

    source = Polygon(loop)
    if source.is_valid:
        return [loop]
    faces = list(polygonize(unary_union(LineString(loop))))
    fills = [(part, _winding(part.representative_point(), loop)) for part in faces]
    directions = {1 if order > 0 else -1 for _, order in fills if order}
    _check(len(directions) == 1, "conflicting glyph windings")
    merged = unary_union([part for part, order in fills if order])
    _check(merged.geom_type == "Polygon" and merged.is_valid and not merged.is_empty,
           "uncertain merged character geometry")
    merged = orient(merged, sign=directions.pop())
    _check(all(merged.contains(part.representative_point()) == bool(order)
               for part, order in fills), "winding coverage changed")
    return [list(ring.coords) for ring in [merged.exterior, *merged.interiors]]


def _project(run):
    """Read WPF's 1000 em polygons. Verify coverage before translating into panel paths."""
    glyphs = run["glyphs"]
    _check(run["em"] == 1000 and len(glyphs) == len(run["text"]) and glyphs, "missing glyph")
    loops, pen = [], 0.0
    for char, item in zip(run["text"], glyphs):
        _check(ord(char) == item["cp"] and item["glyph"] > 0 and
               abs(pen - item["start"]) < 1e-7 and item["advance"] > 0 and
               (not item["rings"]) == char.isspace(), "unattributed glyph")
        for ring in item["rings"]:
            _check(len(ring) >= 8 and len(ring) % 2 == 0 and ring[:2] == ring[-2:]
                   and all(type(n) in (float, int) and math.isfinite(n) for n in ring),
                   "open or invalid WPF contour")
            mapped = list(zip(ring[::2], ring[1::2]))
            _check(len(set(mapped)) >= 3, "degenerate glyph")
            loops.extend(_nonzero(mapped))
        pen += item["advance"]
    _check(abs(pen - run["advance"]) < 1e-7 and loops, "no character coverage")
    # Flattening is from the installed Noto face, never a transcription.
    x, y = zip(*(p for loop in loops for p in loop))
    cx, cy = (min(x) + max(x)) / 2, (min(y) + max(y)) / 2
    factor = run["size100"] / run["em"]
    result = []
    for loop in loops:
        ring = []
        for px, py in loop:
            if ring:
                ring.append("L")
            ring.extend([round((px-cx)*factor, 5), round((py-cy)*factor, 5)])
        result.append(ring)
    return result


def overlay(inputs, data):
    """Reposition a verified source, not an unknown panel, registry or editor."""
    _check(data["family"] == TYPEFACE and data["generator"] == "WPF GlyphTypeface.GetGlyphOutline"
           and data["native_eda"] is False and data["flatten_per_em"] <= 0.0004, "unsupported run")
    face = {row[0]: row[1:] for row in TEXT}
    _check(set(face) == set(data["runs"]) and len(face) == 14, "unexpected caption set")
    out = deepcopy(inputs)
    covered, fonts = set(), set()
    for header, body in out:
        kind = header["type"]
        if kind == "CANVAS":
            _check((body["originX"], body["originY"]) == (0, 0) and
                   (body["width"], body["height"]) == (body["orderWidth"], body["orderHeight"])
                   == ("85mm", "60mm"), "not original die")
            body["width"], body["height"] = [str(size)+"mm" for size in MATERIAL]
        elif kind == "POLY":
            _check(body["matrix"] == BASIS and body["ploys"], "not a raw contour")
            body["ploys"] = [_position(poly) for poly in body["ploys"]]
        elif kind == "STRING":
            name = body["name"]
            run = data["runs"][name]
            text, x, y, size, color, bold = face[name]
            _check(name not in covered and header["id"] == run["id"] and body["value"] == run["text"] == text
                   and body["fontSize"] == run["size100"] == u(size) and
                   body["fontWeight"] == run["weight"] == int(bold) and body["strokeColor"] == color
                   and body["matrix"] == [1, 0, u(x), 0, 1, u(y)] and body["path"] == []
                   and body["align"] == "CENTER_MIDDLE" and body["strokes"] is False,
                   "input text or style not bound")
            fonts.add(run["font_sha256"])
            covered.add(name)
            body["fontFamily"] = TYPEFACE
            body["matrix"] = [1, 0, round(u(x)+OFFSET[0], 3), 0, 1, round(u(y)+OFFSET[1], 3)]
            body["path"] = _project(run)
    _check(covered == set(face) and len(fonts) == 1, "mixed or incomplete typeface")
    return out


def build(original: Path, digest: str, captions: Path, proof: str) -> bytes:
    """No writes. The caller may use exclusive creation on an isolated cold copy."""
    for src, expected in ((original,digest), (captions,proof)):
        _check(src.resolve() == src and not src.is_symlink() and src.stat().st_nlink == 1
               and sha256(src.read_bytes()).hexdigest() == expected, "not a pinned source")
    rows = effective_records(original, "PANEL")
    _check(len(rows) == 42 and len(original.read_bytes().splitlines()) == len(rows),
           "tombstones or history require a different strategy")
    updated = overlay(rows, json.loads(captions.read_bytes()))
    _check(sha256(original.read_bytes()).hexdigest() == digest and
           sha256(captions.read_bytes()).hexdigest() == proof, "inputs changed")
    return ("\n".join(_record(h, b) for h, b in updated) + "\n").encode()
