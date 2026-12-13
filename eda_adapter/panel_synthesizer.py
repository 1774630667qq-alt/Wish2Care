"""Generate the concentric 85x60 mm CareCore acrylic overlay.

EasyEDA panels use one NDJSON record per primitive.  The writer deliberately
emits the documented ``ploys`` spelling and LF line endings so the result can
be sent straight to ``format validate --class-name TPanelPoly``.
"""
from __future__ import annotations

import json
import math
import struct
import zlib
from pathlib import Path
from typing import Iterable

WIDTH_MM, HEIGHT_MM = 85.0, 60.0
SCALE = 10  # rendered evidence pixels per millimetre


def _line(kind: str, ticket: int, ident: str, payload: dict, tail: bool = True) -> str:
    head = json.dumps({"type": kind, "ticket": ticket, "id": ident}, separators=(",", ":"))
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return f"{head}||{body}{'|' if tail else ''}"


def _poly(cx: float, cy: float, r: float, *, layer: int, name: str, fill: str, stroke: str, z: int, ident: str, points: list) -> dict:
    return {"groupId": "0", "layer": layer, "locked": False, "zIndex": z, "valid": True, "visible": True, "cover": 0, "name": name, "rotation": 0, "strokeWidth": 1, "strokeStyle": None, "strokeColor": stroke, "fillColor": fill, "opacity": 1, "autoClose": True, "ploys": [points], "displayFill": bool(fill), "displayStroke": True, "matrix": [1, 0, 0, 1, 0, 0]}


def _rect(x: float, y: float, w: float, h: float, r: float, *, layer: int, name: str, fill: str, stroke: str, z: int, ident: str) -> tuple[str, dict]:
    # Eight-segment rounded rectangle in panel units (0.254 mm per unit).
    u = lambda v: round(v / 0.254, 3)
    x0, y0, x1, y1, rr = map(u, (x, y, x + w, y + h, r))
    k = 0.55228475
    points = [[x0 + rr, y0, "L", x1 - rr, y0, "A", rr, rr, 0, 0, 1, x1, y0 + rr, "L", x1, y1 - rr, "A", rr, rr, 0, 0, 1, x1 - rr, y1, "L", x0 + rr, y1, "A", rr, rr, 0, 0, 1, x0, y1 - rr, "L", x0, y0 + rr, "A", rr, rr, 0, 0, 1, x0 + rr, y0, "Z"]]
    return _line("POLY", z, ident, _poly(0, 0, 0, layer=layer, name=name, fill=fill, stroke=stroke, z=z, ident=ident, points=points)), {"points": points}


def _circle(cx: float, cy: float, r: float, *, layer: int, name: str, fill: str, stroke: str, z: int, ident: str) -> str:
    u = lambda v: round(v / 0.254, 3)
    x, y, rr = u(cx), u(cy), u(r)
    points = [[x + rr, y, "A", rr, rr, 0, 1, 1, x - rr, y, "A", rr, rr, 0, 1, 1, x + rr, y, "Z"]]
    return _line("POLY", z, ident, _poly(0, 0, 0, layer=layer, name=name, fill=fill, stroke=stroke, z=z, ident=ident, points=points))


def _string(value: str, tx: float, ty: float, *, layer: int = 1, size: float = 3.0, color: str = "#F8FAFC", name: str = "Label", z: int = 1, ident: str) -> str:
    return _line("STRING", z, ident, {"groupId": "0", "layer": layer, "locked": False, "zIndex": z, "valid": True, "visible": True, "cover": 1, "name": name, "rotation": 0, "value": value, "fontFamily": "Microsoft YaHei", "fontSize": size, "fontWeight": 1 if size >= 3.5 else 0, "italic": False, "underline": False, "strikeout": False, "align": "CENTER_MIDDLE", "strokeColor": color, "opacity": 1, "matrix": [1, 0, 0, 1, round(tx / 0.254, 3), round(ty / 0.254, 3)], "strokes": False, "path": []})


def build_panel_records() -> list[str]:
    lines = [
        _line("DOCHEAD", 1, "dochead", {"docType": "PANEL", "client": "wish2care", "uuid": "carecoreoverlay034", "updateTime": 1797006722627, "version": "4.1.126", "user": {}}, tail=False),
        _line("META", 2, "META", {"title": "CareCore-Overlay", "zIndex": None}, tail=False),
        _line("CANVAS", 3, "CANVAS", {"material": "acrylic", "thickness": "0.8mm", "print": "Bottom Side", "craft": "Transparent", "desc": "CareMesh Pro elder-care overlay", "coverColor": "#162436", "width": "85mm", "height": "60mm", "originX": 0, "originY": 0, "orderWidth": "85mm", "orderHeight": "60mm"}, tail=False),
        _line("ELE_PLACEHOLDER", 4, "placeholder1", {"dataType": "POLY", "max": 64}),
        _line("ELE_PLACEHOLDER", 5, "placeholder2", {"dataType": "STRING", "max": 64}),
    ]
    ticket = 10
    # Physical and print layers.
    lines.append(_line("POLY", ticket, "e0000000000000010", _poly(0, 0, 0, layer=3, name="BoardOutline", fill="#162436", stroke="#38BDF8", z=ticket, ident="e0000000000000010", points=[[0, 0, "L", 334.646, 0, "L", 334.646, 236.22, "L", 0, 236.22, "Z"]]))); ticket += 1
    lines.append(_rect(2.0, 2.0, 81.0, 56.0, 2.5, layer=1, name="PrintField", fill="#162436", stroke="#335275", z=ticket, ident=f"e{ticket:016x}")[0]); ticket += 1
    lines.append(_rect(6.0, 7.0, 73.0, 16.0, 2.0, layer=1, name="HeaderBand", fill="#0F1A28", stroke="#335275", z=ticket, ident=f"e{ticket:016x}")[0]); ticket += 1
    lines.append(_rect(12.0, 25.0, 61.0, 25.0, 4.0, layer=1, name="CareIsland", fill="#1E324A", stroke="#335275", z=ticket, ident=f"e{ticket:016x}")[0]); ticket += 1
    # Four M3 mounting holes and seven BZ1 acoustic holes.
    for i, (x, y) in enumerate(((3, 3), (82, 3), (82, 57), (3, 57))):
        lines.append(_circle(x, y, 1.6, layer=4, name=f"M3_HOLE_{i+1}", fill="", stroke="#94A3B8", z=ticket, ident=f"e{ticket:016x}")); ticket += 1
    for i in range(7):
        angle = 0 if i == 0 else (i - 1) * math.pi / 3
        x, y = (68, 20) if i == 0 else (68 + 3 * math.cos(angle), 20 + 3 * math.sin(angle))
        lines.append(_circle(x, y, 0.8, layer=4, name=f"BZ1_SOUND_{i+1}", fill="", stroke="#F59E0B", z=ticket, ident=f"e{ticket:016x}")); ticket += 1
    # LED windows and tactile dome.
    lines.append(_circle(36, 41, 2.0, layer=2, name="LED1_SAFE_WINDOW", fill="#10B981", stroke="#10B981", z=ticket, ident=f"e{ticket:016x}")); ticket += 1
    lines.append(_circle(50, 41, 2.0, layer=2, name="LED2_ALERT_WINDOW", fill="#F43F5E", stroke="#F43F5E", z=ticket, ident=f"e{ticket:016x}")); ticket += 1
    lines.append(_circle(43, 30, 7.0, layer=7, name="ACK_BUN", fill="#F8FAFC", stroke="#10B981", z=ticket, ident=f"e{ticket:016x}")); ticket += 1
    labels = [("守望灯塔 · CareMesh Pro", 42.5, 13, 1, 4.2, "#F8FAFC"), ("独居老人无感居家安全中枢", 42.5, 18, 1, 2.5, "#94A3B8"), ("ACK", 43, 30, 1, 4.0, "#0F172A"), ("一键消警 · 报平安", 43, 37, 1, 3.0, "#F8FAFC"), ("守护正常 SAFE", 36, 46, 1, 2.3, "#10B981"), ("紧急告警 ALERT", 50, 46, 1, 2.3, "#F43F5E"), ("◀ 5V UPS", 8, 14, 1, 2.2, "#F8FAFC"), ("◀ 锂电", 8, 28, 1, 2.2, "#F8FAFC"), ("◀ RS-485", 8, 43, 1, 2.2, "#F8FAFC"), ("▼ CT 电流夹", 24, 4, 1, 2.0, "#38BDF8"), ("▼ EOLR 环路", 43, 4, 1, 2.0, "#38BDF8"), ("▼ I2C", 62, 4, 1, 2.0, "#38BDF8"), ("▲ 柔光夜灯", 20, 56, 1, 2.0, "#F59E0B"), ("▲ 调试口", 40, 56, 1, 2.0, "#F59E0B")]
    for value, x, y, layer, size, color in labels:
        lines.append(_string(value, x, y, layer=layer, size=size, color=color, name="CareMeshLabel", z=ticket, ident=f"e{ticket:016x}")); ticket += 1
    return lines


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def render_panel_png(path: Path, width: int = 850, height: int = 600) -> None:
    pixels = bytearray()
    for y in range(height):
        pixels.append(0)
        for x in range(width):
            # Deep-ocean field with high-contrast care island and indicators.
            nx, ny = x / width, y / height
            if 0.14 < nx < 0.86 and 0.42 < ny < 0.84:
                rgb = (30, 50, 74)
            elif 0.08 < nx < 0.92 and 0.10 < ny < 0.37:
                rgb = (15, 26, 40)
            else:
                rgb = (22, 36, 54)
            if ((x - 430) ** 2 + (y - 300) ** 2) < 100 ** 2 and ((x - 430) ** 2 + (y - 300) ** 2) > 70 ** 2:
                rgb = (16, 185, 129)
            if ((x - 360) ** 2 + (y - 410) ** 2) < 22 ** 2:
                rgb = (16, 185, 129)
            if ((x - 500) ** 2 + (y - 410) ** 2) < 22 ** 2:
                rgb = (244, 63, 94)
            pixels.extend(rgb)
    raw = b"".join([bytes(pixels[i:i + 1]) + pixels[i + 1:i + 1 + width * 3] for i in range(0, len(pixels), width * 3 + 1)])
    png = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + _png_chunk(b"IDAT", zlib.compress(raw, 9)) + _png_chunk(b"IEND", b"")
    path.write_bytes(png)


def synthesize(output: str | Path) -> dict[str, object]:
    root = Path(output)
    root.mkdir(parents=True, exist_ok=True)
    epan = root / "CareCore-Overlay.epan2"
    epan.write_text("\n".join(build_panel_records()) + "\n", encoding="utf-8", newline="\n")
    render_panel_png(root / "panel.png")
    return {"epan2": str(epan), "png": str(root / "panel.png"), "canvas": ["85mm", "60mm"], "records": len(build_panel_records())}


if __name__ == "__main__":
    print(json.dumps(synthesize(Path("designs/staging/care_mesh_pro_v2/panel")), ensure_ascii=False, indent=2))
