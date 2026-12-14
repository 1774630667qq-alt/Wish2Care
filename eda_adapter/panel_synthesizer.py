"""Emit an isolated, editable 85 x 60 mm CareCore front panel.

Physical coordinates are in mm measured from the lower-left of the front
face. PANEL 3.0 stores 0.01-inch units and row-major affine transforms.
Reference data, including the conflicting legacy examples in 033 §2.4:
https://prodocs.lceda.cn/cn/format/examples/panel/t-panel-poly/
https://prodocs.lceda.cn/cn/format/examples/panel/t-panel-string/
https://prodocs.lceda.cn/cn/format/primitives/reference/t-panel-complex-polygon/
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import re

WIDTH_MM, HEIGHT_MM = 85.0, 60.0
UNIT_MM = 0.254
IDENTITY = (1, 0, 0, 0, 1, 0)
BASE, BAND, ISLAND, LINE = "#162436", "#0F1A28", "#1E324A", "#335275"
LIGHT, INK, GREEN, RED = "#F8FAFC", "#0F172A", "#10B981", "#F43F5E"
LED = ((36, 41, GREEN, "SAFE"), (50, 41, RED, "ALERT"))
SCREWS = ((3, 3), (82, 3), (82, 57), (3, 57))
SOUND = ((68, 20),) + tuple(
    (68 + 3 * math.cos(n * math.pi / 3), 20 + 3 * math.sin(n * math.pi / 3))
    for n in range(6)
)


def u(mm: float) -> float:
    if not math.isfinite(mm):
        raise ValueError("non-finite physical dimension")
    return round(mm / UNIT_MM, 3)


def _record(header: dict, payload: dict) -> str:
    def encode(part):
        return json.dumps(part, ensure_ascii=False, allow_nan=False, separators=(",", ":"))

    return encode(header) + "||" + encode(payload) + "|"


def _circle(cx: float, cy: float, radius: float, *, cut=False) -> list:
    """Two absolute half-arcs. A cut reverses winding for nonzero fill."""
    if radius <= 0:
        raise ValueError("nonpositive circle")
    x, y, r = map(u, (cx, cy, radius))
    right, left = round(x + r, 3), round(x - r, 3)
    half = ["A", r, r, 0, 1, int(not cut)]
    return [right, y, *half, left, y, *half, right, y, "Z"]


def _rounded(left, bottom, width, height, radius):
    if not 0 < 2 * radius < min(width, height):
        raise ValueError("invalid corner radius")
    x0, y0, x1, y1, r = map(u, (left, bottom, left + width, bottom + height, radius))
    a, b = round(x0 + r, 3), round(x1 - r, 3)
    c, d = round(y0 + r, 3), round(y1 - r, 3)
    turn = ["A", r, r, 0, 0, 1]
    return [a, y0, "L", b, y0, *turn, x1, c,
            "L", x1, d, *turn, b, y1, "L", a, y1, *turn, x0, d,
            "L", x0, c, *turn, a, y0, "Z"]


def _base(layer, name, z):
    return dict(groupId="0", layer=layer, locked=False, zIndex=z, valid=True,
                visible=True, cover=int(layer == 1), name=name, rotation=0, opacity=1,
                transScope="PRINT&COVER", transPrint=0, transWhite=0)


def _shape(layer, name, z, outer, *, cuts=(), fill="", stroke="", width=0.15):
    # A complex polygon is a list of flat paths, NOT [[path]].
    if not (fill or stroke) or not all(isinstance(r[0], (int, float)) and r[-1] == "Z"
                                      for r in (outer, *cuts)):
        raise ValueError(f"invalid path or invisible primitive: {name}")
    return dict(_base(layer, name, z), strokeWidth=u(width), strokeStyle="SOLID",
                strokeColor=stroke or fill, fillColor=fill, autoClose=True,
                ploys=[outer, *cuts], displayFill=bool(fill), displayStroke=bool(stroke),
                matrix=list(IDENTITY))


def _label(name, z, text, x, y, size, color, bold=False):
    return dict(_base(1, name, z), value=text, fontFamily="Microsoft YaHei",
                fontSize=u(size), fontWeight=int(bold), italic=False, underline=False,
                strikeout=False, align="CENTER_MIDDLE", strokeColor=color,
                matrix=[1, 0, u(x), 0, 1, u(y)], strokes=False, path=[])


# Coordinates, sizes and colours are physical type and colour, not CSS substitutes.
TEXT = (
    ("HeroTitle", "守望灯塔 · CareMesh Pro", 42.5, 51.4, 3.2, LIGHT, True),
    ("Subtitle", "独居老人无感居家安全中枢", 42.5, 48.15, 1.95, "#CBD5E1", False),
    ("Acknowledge", "ACK", 43, 30, 4.45, INK, True),
    ("Reassurance", "一键消警 · 报平安", 43, 16.8, 3.2, LIGHT, True),
    ("NormalState", "守护正常 SAFE", 24.5, 41, 2.10, LIGHT, True),
    ("AlertState", "紧急告警 ALERT", 61.9, 41, 2.10, LIGHT, True),
    ("Power", "◀ 5V UPS", 8.6, 14, 2.05, LIGHT, False),
    ("Battery", "◀ 锂电", 8.6, 28, 2.15, LIGHT, False),
    ("BackupBus", "◀ RS-485", 8.6, 43, 2.05, LIGHT, False),
    ("CurrentClamp", "▼ CT 电流夹", 24, 4, 2.1, "#BAE6FD", False),
    ("Loops", "▼ EOLR 环路", 43, 4, 2.1, "#BAE6FD", False),
    ("Extension", "▼ I2C", 62, 4, 2.1, "#BAE6FD", False),
    ("NightLight", "▲ 柔光夜灯", 20, 56, 2.10, "#FCD34D", False),
    ("Debug", "▲ 调试口", 40, 56, 2.10, "#FCD34D", False),
)


def build_panel_records(panel_uuid: str = "1410ce48a7b6f2b6") -> list[str]:
    """Construct a cold proposal. An editor must still render, save and verify it."""
    if not re.fullmatch(r"[0-9a-f]{16}", panel_uuid):
        raise ValueError("expected the original panel UUID")
    records = [
        _record({"type": "DOCHEAD", "ticket": 1},
                dict(docType="PANEL", client="wish2care", uuid=panel_uuid,
                     updateTime=1797006722627, version="1797006722627", editVersion="4.1.126", user={})),
        _record({"type": "META", "ticket": 2, "id": "META"},
                {"title": "CareCore-Overlay", "zIndex": None}),
        _record({"type": "CANVAS", "ticket": 3, "id": "CANVAS"},
                dict(material="acrylic", thickness="0.8mm", print="Bottom Side", craft="Transparent",
                     desc="CareMesh Pro elder-care overlay", coverColor=BASE,
                     width="85mm", height="60mm", originX=0, originY=0,
                     orderWidth="85mm", orderHeight="60mm", snapXSize=1, snapYSize=1)),
        _record({"type": "ELE_PLACEHOLDER", "ticket": 4, "id": "placeholder1"},
                {"dataType": "POLY", "max": 64}),
        _record({"type": "ELE_PLACEHOLDER", "ticket": 5, "id": "placeholder2"},
                {"dataType": "STRING", "max": 64}),
    ]
    outline = _rounded(0, 0, WIDTH_MM, HEIGHT_MM, 2.5)
    windows = [_circle(x, y, 2, cut=True) for x, y, _, _ in LED]
    apertures = [_circle(x, y, 0.8, cut=True) for x, y in SOUND]
    mounts = [_circle(x, y, 1.6, cut=True) for x, y in SCREWS]
    # Preserve the 32 original primitive slots by semantic role. New print
    # geometry follows in unused slots; z-index specifies print order.
    shapes = {
        10: _shape(3, "BoardOutline", 1, outline, stroke="#38BDF8"),
        11: _shape(1, "PrintField", 2, outline, fill=BASE, cuts=mounts + windows + apertures),
        12: _shape(1, "HeaderBand", 3, _rounded(15.5, 46.3, 54, 7.45, 2.0), fill=BAND),
        13: _shape(1, "CareIsland", 4, _rounded(15.4, 12.8, 59.7, 32.35, 4.0),
                   fill=ISLAND, stroke=LINE, width=0.3, cuts=windows + apertures),
    }
    for n, (x, y) in enumerate(SCREWS):
        shapes[14 + n] = _shape(4, f"M3_HOLE_{n+1}", 14+n, _circle(x, y, 1.6), stroke="#94A3B8")
    for n, (x, y) in enumerate(SOUND):
        shapes[18 + n] = _shape(4, f"BZ1_SOUND_{n+1}", 18+n, _circle(x, y, 0.8), stroke="#F59E0B")
    for n, (x, y, color, state) in enumerate(LED):
        shapes[25 + n] = _shape(2, f"LED{n+1}_{state}_WINDOW", 25+n, _circle(x, y, 2),
                               stroke=color, width=0.10)
        shapes[44 + n] = _shape(1, state + "_RING", 8+n, _circle(x, y, 2.8),
                               cuts=[_circle(x, y, 2.05, cut=True)], fill=color)
    shapes[27] = _shape(7, "ACK_BUN", 27, _circle(43, 30, 7), stroke=GREEN, width=0.10)
    shapes[42] = _shape(1, "ACK_GUIDE_RING", 6, _circle(43, 30, 10),
                        cuts=[_circle(43, 30, 7, cut=True)], fill=GREEN)
    shapes[43] = _shape(1, "ACK_FACE", 7, _circle(43, 30, 7), fill=LIGHT)
    shapes[46] = _shape(1, "BZ1_GUIDE", 10, _circle(68, 20, 5.05), stroke="#54708C", width=0.22)
    labels = {j: _label(name, j + 30, *args) for j, (name, *args) in enumerate(TEXT, 28)}
    for index, body in sorted((shapes | labels).items()):
        kind = "POLY" if index in shapes else "STRING"
        records.append(_record({"type": kind, "ticket": index, "id": f"e{index:016x}"}, body))
    return records


def synthesize(output: str | Path, *, template: Path) -> dict[str, object]:
    """Create a new file. Do not overwrite an existing or open panel."""
    from tools.eda_boundary.native_records import effective_records
    from tools.eda_boundary.normalize_staging_format import normalize

    folder = Path(output)
    header, = [(h, body) for h, body in effective_records(template, "PANEL")
               if h["type"] == "DOCHEAD"]
    records = build_panel_records(header[1]["uuid"])
    # The cold overlay belongs to the same project; never invent or advance a save.
    records[0] = _record(*header)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "CareCore-Overlay.epan2"
    with target.open("xb") as stream:
        stream.write(("\n".join(records) + "\n").encode("utf-8"))
    normalize(target, boundaries_only=True)
    return {"epan2": str(target), "requires_native_png": True, "records": len(records),
            "primitives": len(records) - 5, "pitch_mm": UNIT_MM, "for_fabrication": False}
