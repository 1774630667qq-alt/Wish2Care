"""Measure the generated PANEL proposal, independently of the generator.

This is an offline design check, not evidence of editor rendering or production.
Only the prescribed 3.0 path/transform dialect is accepted. Fail closed when an
editor rewrites its geometry into a different, not-yet-calibrated representation.
"""
from __future__ import annotations

from collections import Counter
import math
from pathlib import Path
import re

from tools.eda_boundary.native_records import effective_records

PITCH_MM = 0.254
MIL_MM = 0.0254
LABELS = {
    "HeroTitle": "守望灯塔 · CareMesh Pro",
    "Subtitle": "独居老人无感居家安全中枢",
    "Acknowledge": "ACK",
    "Reassurance": "一键消警 · 报平安",
    "NormalState": "守护正常 SAFE",
    "AlertState": "紧急告警 ALERT",
    "Power": "◀ 5V UPS",
    "Battery": "◀ 锂电",
    "BackupBus": "◀ RS-485",
    "CurrentClamp": "▼ CT 电流夹",
    "Loops": "▼ EOLR 环路",
    "Extension": "▼ I2C",
    "NightLight": "▲ 柔光夜灯",
    "Debug": "▲ 调试口",
}
MOUNTS = ((3, 3), (82, 3), (82, 57), (3, 57))
MATCH = {"BZ1": "BZ1_SOUND_1", "LED1": "LED1_SAFE_WINDOW",
         "LED2": "LED2_ALERT_WINDOW", "SW1": "ACK_BUN"}


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _near(measured, wanted, message, limit=0.00055):
    _require(len(measured) == len(wanted) and all(
        math.isfinite(a) and abs(a - b) <= limit for a, b in zip(measured, wanted)
    ), f"{message}: {measured} vs {wanted}")


def _mm(*coordinates):
    return tuple(n * PITCH_MM for n in coordinates)


def _disc(tokens, reverse=False):
    _require(len(tokens) == 19 and tokens[2] == tokens[10] == "A" and tokens[-1] == "Z",
             "not two native half arcs")
    x, y = tokens[:2]
    r = tokens[3]
    _require(r > 0 and tokens[3:8] == tokens[11:16] == [r, r, 0, 1, int(not reverse)],
             "not a circle or incorrect nonzero winding")
    _near(tokens[8:10], (x - 2 * r, y), "arc midpoint", 1e-6)
    _near(tokens[16:18], (x, y), "arc closure", 1e-6)
    return _mm(x - r, y, 2 * r)


def _outline(tokens):
    _require(len(tokens) == 47 and tokens[-1] == "Z", "unclosed rounded board")
    points = [(2.5, 0), (82.5, 0), (85, 2.5), (85, 57.5), (82.5, 60),
              (2.5, 60), (0, 57.5), (0, 2.5), (2.5, 0)]
    _near(_mm(*tokens[:2]), points[0], "outline start")
    for n in range(4):
        k = 2 + n * 11
        _require(tokens[k] == "L" and tokens[k+3] == "A" and
                 tokens[k+6:k+9] == [0, 0, 1], "inverted corner")
        _near(_mm(*tokens[k+1:k+3]), points[2*n+1], "outline edge")
        _near(_mm(*tokens[k+4:k+6]), (2.5, 2.5), "corner radius")
        _near(_mm(*tokens[k+9:k+11]), points[2*n+2], "outline corner")


def _physical_alignment(hub: Path, circles):
    rows = effective_records(hub, "PCB")
    parts = {h["id"]: b for h, b in rows if h["type"] == "COMPONENT"}
    ids = [(b["value"], b["parentId"]) for h, b in rows if h["type"] == "ATTR"
           and b.get("key") == "Designator"]
    _require(len(ids) == len(dict(ids)) == len(parts) == 65 and
             {k for _, k in ids} == set(parts), "missing/ambiguous Hub designators")
    refs = dict(ids)
    measurements = {}
    for ref, marker in MATCH.items():
        part = parts[refs[ref]]
        xy = part["x"] * MIL_MM, part["y"] * MIL_MM
        center = circles[marker][:2]
        # PCB 0.1 mil grid, panel 0.001 internal-unit grid. Independent rounding.
        _near(xy, center, ref, 0.00141)
        measurements[ref] = {"native_id": refs[ref], "board_center_mm": xy,
                             "panel_center_mm": center, "offset_mm": math.dist(xy, center)}
    holes = []
    for h, b in rows:
        if h["type"] != "FILL" or b.get("layerId") != 12:
            continue
        _require(not b["netName"] and len(b["path"]) == 1 and b["path"][0][0] == "CIRCLE",
                 "unknown Hub mechanical slot")
        _, x, y, r = b["path"][0]
        holes.append((x * MIL_MM, y * MIL_MM, 2 * r * MIL_MM))
    _require(len(holes) == 4, "not four mechanical openings")
    for n in range(1, 5):
        circle = circles[f"M3_HOLE_{n}"]
        _require(sum(max(abs(x - y) for x, y in zip(h, circle)) <= 0.00055 for h in holes) == 1,
                 f"M3 #{n} does not have exactly one matching Hub slot")
    return measurements


def review_panel(panel: Path, hub: Path | None = None):
    """Inspect actual effective records. No call to the EDA application."""
    _require(b"\r" not in panel.read_bytes(), "panel uses CR instead of LF")
    rows = effective_records(panel, "PANEL")
    canvas, = [b for h, b in rows if h["type"] == "CANVAS"]
    _require([canvas[k] for k in ("width", "height", "orderWidth", "orderHeight")] ==
             ["85mm", "60mm", "85mm", "60mm"], "wrong sheet dimensions")
    geometry, text, ids, layers = {}, {}, set(), Counter()
    for h, b in rows:
        if h["type"] not in ("POLY", "STRING"):
            continue
        key = h["id"]
        name = b["name"]
        _require(re.fullmatch(r"e[a-f0-9]{16}", key) and key not in ids and name and
                 name not in geometry and name not in text, "duplicate/invalid panel identity")
        _require(b["visible"] and b["valid"] and b["opacity"] == 1 and "x" not in b and
                 "y" not in b, "hidden or misplaced panel data")
        ids.add(key)
        layers[b["layer"]] += 1
        ma = b["matrix"]
        _require(len(ma) == 6 and [ma[j] for j in (0, 1, 3, 4)] == [1, 0, 0, 1],
                 "wrong native affine basis")
        if h["type"] == "POLY":
            _require(ma[2] == ma[5] == 0 and b["ploys"] and all(
                len(p) > 3 and type(p[0]) in (float, int) and p[-1] == "Z" for p in b["ploys"]
            ), "nested, displaced or open contour")
            geometry[name] = b
        else:
            _require(b["layer"] == 1 and b["align"] == "CENTER_MIDDLE" and
                     b["fontSize"] * PITCH_MM >= 1.9 and not b["strokes"], "unreadable text")
            text[name] = b
    _require(len(ids) >= 30 and set(layers) == {1, 2, 3, 4, 7} and layers[3] == 1
             and layers[2] == 2 and layers[4] == 11 and layers[7] == 1, "incorrect panel topology")
    # A later atom can overwrite an earlier one with the same ID. Check the
    # surviving roles; repeated history itself can be legitimate in PANEL 3.
    must_have = {
        "PrintField", "CareIsland", "HeaderBand", "BoardOutline", "ACK_GUIDE_RING", "ACK_FACE",
        "ACK_BUN", "SAFE_RING", "ALERT_RING", "LED1_SAFE_WINDOW", "LED2_ALERT_WINDOW",
        *(f"M3_HOLE_{n}" for n in range(1, 5)), *(f"BZ1_SOUND_{n}" for n in range(1, 8)),
    }
    _require(must_have <= geometry.keys(), f"missing elements: {sorted(must_have - geometry.keys())}")
    _require({k: b["value"] for k, b in text.items()} == LABELS, "wrong legends or language")
    ack = text["Acknowledge"]
    _require(ack["fontWeight"] == 1 and ack["strokeColor"] == "#0F172A" and
             ack["fontSize"] * PITCH_MM > 4, "ACK style")
    _near(_mm(ack["matrix"][2], ack["matrix"][5]), (43, 30), "ACK origin")
    _require(geometry["BoardOutline"]["layer"] == 3 and
             len(geometry["BoardOutline"]["ploys"]) == 1, "outline layer")
    _outline(geometry["BoardOutline"]["ploys"][0])
    for name, expected in (("PrintField", "#162436"), ("HeaderBand", "#0F1A28"),
                           ("CareIsland", "#1E324A"), ("ACK_GUIDE_RING", "#10B981"),
                           ("ACK_FACE", "#F8FAFC"), ("SAFE_RING", "#10B981"),
                           ("ALERT_RING", "#F43F5E")):
        item = geometry[name]
        _require(item["layer"] == 1 and item["displayFill"] and
                 item["fillColor"] == expected, name + ": print required")
    expected = {"ACK_GUIDE_RING": (1, 43, 30, 20), "ACK_FACE": (1, 43, 30, 14),
                "ACK_BUN": (7, 43, 30, 14), "LED1_SAFE_WINDOW": (2, 36, 41, 4),
                "LED2_ALERT_WINDOW": (2, 50, 41, 4), "SAFE_RING": (1, 36, 41, 5.6),
                "ALERT_RING": (1, 50, 41, 5.6), "BZ1_SOUND_1": (4, 68, 20, 1.6)}
    for j, (x, y) in enumerate(MOUNTS, 1):
        expected[f"M3_HOLE_{j}"] = (4, x, y, 3.2)
    for j in range(6):
        a = math.pi * j / 3
        expected[f"BZ1_SOUND_{j+2}"] = (4, 68 + 3 * math.cos(a), 20 + 3 * math.sin(a), 1.6)
    circles = {}
    for name, (layer, *dimensions) in expected.items():
        shape = geometry[name]
        _require(shape["layer"] == layer, name + ": layer changed")
        circles[name] = _disc(shape["ploys"][0])
        _near(circles[name], dimensions, name)
        if layer == 2:
            _require(shape["transScope"] == "PRINT&COVER" and
                     shape["transPrint"] == shape["transWhite"] == 0, "LED mask")
    for name, hole in (("ACK_GUIDE_RING", 14), ("SAFE_RING", 4.1), ("ALERT_RING", 4.1)):
        outer, inner = geometry[name]["ploys"]
        _near(_disc(inner, reverse=True), (*_disc(outer)[:2], hole), name + ": inner")
    for name in ("PrintField", "CareIsland"):
        cuts = [_disc(p, reverse=True) for p in geometry[name]["ploys"][1:]]
        for marker, (layer, *_) in expected.items():
            if layer not in (2, 4) or name == "CareIsland" and marker.startswith("M3"):
                continue
            _require(cuts.count(circles[marker]) == 1, name + ": missing cut for " + marker)
    alignment = _physical_alignment(hub, circles) if hub else {}
    return {"layers": dict(layers), "element_count": len(ids), "circles_mm": circles,
            "center_comparison": alignment, "physical_measurement": False,
            "native_render_verified": False, "for_fabrication": False}
