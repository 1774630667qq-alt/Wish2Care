"""Measured CareMesh Pro R5 shared-pad targets. Coordinates in board mm.

The embedded copper bounds and silk parameters were recorded independently
at native placement; the R5 projection is checked against them, not used
to regenerate them. A re-layout must update these records under review.
The historical evidence and original measurements are tested separately.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import cos, radians, sin


@dataclass(frozen=True)
class Probe:
    board: int
    point: str
    net: str
    land_id: str
    bbox: tuple[float, float, float, float]
    arc_id: str
    arc_center: tuple[float, float]
    radius_mil: int
    start: int
    end: int
    caption_id: str
    caption: str
    caption_xy: tuple[float, float]

    @property
    def center(self):
        x0, y0, x1, y1 = self.bbox
        return round((x0+x1)/2, 4), round((y0+y1)/2, 4)

    def arc(self):
        # Actual polyline grid is 0.1 mil. The arc centre is on the
        # grid and differs from the unrounded centre of the land.
        coords = []
        for angle in range(self.start, self.end+1, 5):
            rot = radians(angle)
            for c, offset in zip(self.arc_center, (cos(rot), sin(rot))):
                coords.append(round(round(c / .0254 + self.radius_mil * offset, 1) * .0254, 4))
        return coords[:2] + ["L"] + coords[2:]


PROBES = {
    "TP_CORE_3V3": Probe(0, "R26.1", "3V3", "e69073da529dcf03e13",
        (54.0426783, 15.6690568, 54.8491537, 16.5330632), "6810dc015d0e512d",
        (54.4449, 16.10106), 55, 45, 315, "484ec986fc03e975", "3V3", (54.4449, 18.3871)),
    "TP_CORE_VSYS": Probe(0, "Q1.3", "VSYS", "0016f835ec4d7831e2",
        (14.8498306, 27.6010116, 15.8498286, 28.40101), "a2f4aaea90e3ab85",
        (15.34922, 28.00096), 93, 55, 305, "f40a850dbe56e496", "VSYS", (13.5052, 30.9982)),
    "TP_CORE_VREF": Probe(0, "R16.2", "VREF_DIV", "2db1fe38d3c116f0e12",
        (32.5497063, 12.2679968, 33.3561817, 13.1320032), "5af25036962765ee",
        (32.95396, 12.7), 55, 225, 495, "37eccb4f5f007653", "VREF", (35.621, 12.7)),
    "TP_WET_3V3": Probe(1, "R6.1", "3V3", "6727eb59cc91d82ae13",
        (12.5677168, 22.8438583, 13.4317232, 23.6503337), "5ce7f64933262043",
        (12.99972, 23.24608), 55, 135, 405, "3c9d920f065dcf0e", "3V3", (12.9997, 20.9601)),
    "TP_PAGER_3V3": Probe(2, "R7.1", "3V3", "ed7fdbc26163e14ee13",
        (54.2668968, 38.1422783, 55.1309032, 38.9487537), "a308d9df1639d649",
        (54.6989, 38.5445), 55, 205, 410, "1a4dc0494db9419a", "3V3", (54.6989, 36.2585)),
}


def measured_target(board, probe):
    """Require an exact R5 pad/land/mark association, not a nearest point."""
    all_pads = [(part, pad) for part in board["components"] for pad in part["pads"]]
    choices = [(part, pad) for part, pad in all_pads if pad["native_id"] == probe.land_id]
    if len(choices) != 1:
        raise ValueError(f"{probe.point}: no unique recorded land")
    part, pad = choices[0]
    parent, number = probe.point.split(".")
    if (part["ref"] != parent or part["native_id"] != probe.land_id[:16]
            or not part["native_id"] or pad["n"] != number or pad["net"] != probe.net
            or sum(p["ref"] == parent and q["n"] == number for p, q in all_pads) != 1
            or pad["type"] != "RECT" or part["rotation"] not in (0, 90, 180, 270)):
        raise ValueError(f"{probe.point}: land identity mismatch")
    x0, y0, x1, y1 = probe.bbox
    size = pad["w"], pad["h"]
    if part["rotation"] % 180:
        size = size[::-1]
    world = tuple(round(c * .0254, 7) for c in pad["world_mil"])
    exact = round((x0+x1)/2, 7), round((y0+y1)/2, 7)
    if world != exact or size != (round(x1-x0, 4), round(y1-y0, 4)):
        raise ValueError(f"{probe.point}: measured bounds mismatch")
    rot = radians(part["rotation"])
    expected = (part["x"] + cos(rot)*pad["x"] - sin(rot)*pad["y"],
                part["y"] + sin(rot)*pad["x"] + cos(rot)*pad["y"])
    # Local and component positions are each rounded to 0.0001 mm.
    if not all(abs(a-b) <= .000101 for a, b in zip(expected, world)):
        raise ValueError(f"{probe.point}: detached component transform")
    marks = [m for m in board["markers"] if m["id"] == probe.arc_id]
    legends = [t for t in board["legend"] if t["id"] == probe.caption_id]
    if (len(marks) != 1 or marks[0]["pad_id"] != probe.land_id
            or marks[0]["net"] != probe.net or marks[0]["path"] != probe.arc()
            or marks[0]["width"] != .127 or len(legends) != 1
            or legends[0]["text"] != probe.caption or legends[0]["ref"] is not None
            or tuple(legends[0]["xy"]) != probe.caption_xy or legends[0]["angle"] != 0
            or legends[0]["height"] != .762):
        raise ValueError(f"{probe.point}: missing, detached or wrong silk")
    return part, pad, marks[0]
