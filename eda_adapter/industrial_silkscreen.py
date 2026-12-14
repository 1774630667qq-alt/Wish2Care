"""Plan top-layer silkscreen in native mil. Does not import EDA or edit board files.

Inputs are the per-board measured layer-3 label and layer-1 pad inventories,
with the actual package bodies, vias, cutouts, board extent and RF exclusion.
Coordinates are positive Y up. The physical marker uses the exact centre of a
probeable named pad, never a projected CAD anchor or a newly invented pad.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from math import ceil, floor, hypot, isfinite
from typing import Iterable

Rect = tuple[float, float, float, float]
MM = 0.0254
STEP = 0.1
REF_OFFSET = 15.0
REF_SIZE = 35.0
REF_STROKE = 6.0
TEXT_GAP = 6.2
EDGE_GAP = 12.0
INK_TO_PAD = 6.2
ORIENTATIONS = ("north", "south", "east", "west")
FONT = "\u9ed1\u4f53"


def _rect(v: Iterable[float]) -> Rect:
    x, y, u, w = map(float, v)
    if not all(map(isfinite, (x, y, u, w))) or x >= u or y >= w:
        raise ValueError(f"degenerate envelope {(x, y, u, w)}")
    return x, y, u, w


def _grow(box: Rect, pad: float) -> Rect:
    x, y, u, w = box
    return x - pad, y - pad, u + pad, w + pad


def _cross(l: Rect, r: Rect, margin: float = 0.0) -> bool:
    return (l[0] <= r[2]+margin and l[2] >= r[0]-margin and
            l[1] <= r[3]+margin and l[3] >= r[1]-margin)


def _distance(a: Rect, b: Rect) -> float:
    return hypot(max(a[0]-b[2], b[0]-a[2], 0), max(a[1]-b[3], b[1]-a[3], 0))


def _around(x: float, y: float, w: float, h: float) -> Rect:
    return x-w/2, y-h/2, x+w/2, y+h/2


@dataclass(frozen=True, slots=True)
class Mark:
    """Text centre and conservative ink rectangle, not a bounding circle."""
    key: str
    text: str
    x: float
    y: float
    rotation: int
    height: float
    stroke: float
    side: str
    rank: float

    @property
    def ink(self) -> Rect:
        w, h = dimensions(self.text, self.height, self.rotation)
        return _grow(_around(self.x, self.y, w, h), self.stroke/2)


def dimensions(text: str, size: float, angle: int) -> tuple[float, float]:
    """Bound ASCII half-width and full-width glyphs of the calibrated font."""
    if not text or any(ord(c) < 32 for c in text) or angle not in {0, 90, 180, 270}:
        raise ValueError((text, angle))
    width = size * sum(0.5 if c.isascii() else 1.0 for c in text)
    return (width, size) if angle % 180 == 0 else (size, width)


def _choose_ticks(ranges, wish: float) -> list[float]:
    result = set()
    for low, high in ranges:
        low = ceil((low + 0.01) / STEP)
        high = floor((high - 0.01) / STEP)
        if low > high:
            continue
        center = min(high, max(low, round(wish / STEP)))
        for value in (center, low, high, (low+high)//2, (2*low+high)//3, (low+2*high)//3):
            result.add(round(value*STEP, 1))
    return sorted(result, key=lambda u: (abs(u-wish), u))


class Board:
    def __init__(self, raw: dict, *, include_bodies: bool = True):
        self.raw = raw
        self.number = raw["number"]
        self.w, self.h = raw["width"], raw["height"]
        self.extent = _rect((0, 0, self.w, self.h))
        self.inner = _grow(self.extent, -EDGE_GAP)
        self.bodies = {k: _rect(v) for k, v in raw["bodies"].items()}
        self.rf = _rect(raw["rf"])
        self.blocks: dict[str, Rect] = {}
        for kind, record in (("via", raw["vias"]), ("pad", raw["pads"]),
                             ("hole", raw["holes"]), ("legend", raw["fptext"])):
            for key, value in record.items():
                if kind == "pad":
                    value = value["bounds"]
                self.blocks[kind + ":" + key] = _grow(
                    _rect(value), INK_TO_PAD if kind != "legend" else TEXT_GAP)
        self.blocks["rf"] = _grow(self.rf, 5)
        if include_bodies:
            for key, rect in self.bodies.items():
                self.blocks["package:" + key] = _grow(rect, 2.5)
        if set(self.bodies) != set(raw["refs"]):
            raise ValueError("missing body or label")

    def free(self, ink: Rect) -> bool:
        a, b, c, d = self.inner
        x, y, u, v = ink
        return (x > a and y > b and u < c and v < d
                and not any(_cross(ink, t) for t in self.blocks.values()))

    def centres(self, axis, fixed, span, wish, w, h):
        """Subtract closed, expanded projected obstacles; slide only along a side."""
        half = (w/2, h/2)
        k = 1-axis
        if not self.inner[k]+half[k] < fixed < self.inner[k+2]-half[k]:
            return []
        start = max(self.inner[axis]+half[axis], span[0])
        end = min(self.inner[axis+2]-half[axis], span[1])
        if start >= end:
            return []
        taken = []
        for r in self.blocks.values():
            if r[k]-half[k] <= fixed <= r[k+2]+half[k]:
                u = r[axis]-half[axis]
                v = r[axis+2]+half[axis]
                if u < end and v > start:
                    taken.append((u, v))
        valid = []
        for u, v in sorted(taken):
            if start < u:
                valid.append((start, min(u, end)))
            start = max(start, v)
            if start >= end:
                break
        if start < end:
            valid.append((start, end))
        return _choose_ticks(valid, wish)

    def flank(self, key, base, text, height, stroke, directions, rotations,
              gap, overlap=10, margin=0, base_rank=0):
        picks = []
        for sign, angle in product(directions, rotations):
            axis = 0 if sign in ("north", "south") else 1
            normal = 1-axis
            positive = sign in ("north", "east")
            w, h = dimensions(text, height, angle)
            delta = (w, h)[normal]/2 + gap
            at = base[normal+2]+delta if positive else base[normal]-delta
            at = round(at, 1)
            center = (base[axis]+base[axis+2])/2
            stretch = (w, h)[axis]/2 - overlap + margin
            span = base[axis]-stretch, base[axis+2]+stretch
            movable = self.centres(axis, at, span, center, w+stroke, h+stroke)
            for pos in movable:
                x, y = (pos, at) if axis == 0 else (at, pos)
                # Prefer horizontal reading, near the centre of the selected side.
                dist = abs(pos - center)
                rank = (base_rank + dist/4 + (angle % 180 != 0)*9
                        + ORIENTATIONS.index(sign)*1.2)
                mark = Mark(key, text, x, y, angle, height, stroke, sign, rank)
                if key.startswith("ref:"):
                    nearest = min((_distance(mark.ink, b) for r, b in self.bodies.items()
                                   if r != text), default=float("inf"))
                    rank += 3.0 * max(0, 20-nearest)
                    if nearest < _distance(mark.ink, base):
                        rank += 70
                    mark = Mark(key, text, x, y, angle, height, stroke, sign, rank)
                if not key.startswith("ref:"):
                    clear = min(_distance(mark.ink, rect) for rect in self.bodies.values())
                    rank += 4.0 * max(0, 8-clear)
                    mark = Mark(key, text, x, y, angle, height, stroke, sign, rank)
                if not self.free(mark.ink):
                    raise AssertionError("unsafe interval boundary")
                picks.append(mark)
        return sorted(picks, key=lambda m: (m.rank, m.rotation, m.x, m.y))

    def references(self):
        return {ref: self.flank("ref:"+ref, body, ref, REF_SIZE, REF_STROKE,
                                ORIENTATIONS, (0, 90), REF_OFFSET, overlap=5)
                for ref, body in sorted(self.bodies.items())}



# Actual pin order (ascending pin number, not a guessed mating normal).
# A 180/270 degree turn is intentional: row direction points towards the last pin.
PORTS = {
    1: {
        "J1": ("east", 90, "5V USB-C UPS", ()),
        "J2": ("east", 90, "BAT [+ | -]", ("VBAT", "GND")),
        "J3": ("south", 180, "UART [3V|G|TX|RX]", ("3V3", "GND", "TXD0", "RXD0")),
        "J4": ("east", 90, "RS485 [A | B | G]", ("RS485_A", "RS485_B", "GND")),
        "J5": ("north", 0, "SCT-013 CT", ()),
        "J6": ("north", 0, "EOLR [L1|L2|G]", ("EOLR1_ADC", "EOLR2_ADC", "GND")),
        "J7": ("north", 0, "I2C [3V|G|DA|CL]", ("3V3", "GND", "I2C_SDA", "I2C_SCL")),
        "J8": ("south", 180, "LIGHT [+ | -]", ("3V3", "NIGHT_LIGHT_LOW")),
    },
    2: {
        "J1": ("east", 90, "BAT [+ | -]", ("VBAT", "GND")),
        "J2": ("west", 270, "UART [3V|G|TX|RX]", ("3V3", "GND", "TXD0", "RXD0")),
        "J3": ("east", 90, "DOOR [IN|G]", ("DOOR_CONTACT", "GND")),
        "J4": ("north", 0, "WATER [3V|ADC]", ("3V3", "WATER_ADC")),
        "J5": ("north", 0, "RADAR [B|RET|OUT|G]", ("VBAT", "RADAR_RETURN", "RADAR_OUT", "GND")),
    },
    3: {
        "J1": ("east", 90, "5V USB-C UPS", ()),
        "J2": ("east", 90, "BAT [+ | -]", ("VBAT", "GND")),
        "J3": ("south", 180, "UART [3V|G|TX|RX]", ("3V3", "GND", "TXD0", "RXD0")),
        "J4": ("east", 90, "RS485 [A | B | G]", ("RS485_A", "RS485_B", "GND")),
        "J5": ("north", 0, "VIB [+ | -]", ("3V3", "VIB_LOW")),
    },
}


def check_row(board: Board, ref: str, angle: int, expected: tuple[str, ...]):
    pins = [p for p in board.raw["pads"].values() if p["ref"] == ref and p["net"]]
    if not expected:
        if ref == "J1" and {"VBUS", "GND", "CC1", "CC2"} == {p["net"] for p in pins}:
            return
        if ref == "J5" and board.number == 1 and {p["pin"]: p["net"] for p in pins} == {
                "1": "VREF_DIV", "4": "CT_SENSE"}:
            return
        raise ValueError(f"{ref}: USB or current clamp does not match")
    pins.sort(key=lambda p: int(p["pin"]))
    if tuple(p["net"] for p in pins) != expected or [int(p["pin"]) for p in pins] != list(range(1, len(expected)+1)):
        raise ValueError(f"{ref}: connector mapping changed")
    vector = [(1, 0), (0, 1), (-1, 0), (0, -1)][angle//90]
    for p, q in zip(pins, pins[1:]):
        dx, dy = [b-a for a, b in zip(p["center"], q["center"])]
        projection = dx*vector[0] + dy*vector[1]
        tangent = dx*vector[1] - dy*vector[0]
        if not 95 < projection < 103 or abs(tangent) > 0.15:
            raise ValueError(f"{ref}: pin order is not the printed orientation")


def legends(board: Board):
    marks = {}
    spec = PORTS[board.number]
    if {r for r in board.bodies if r.startswith("J")} != set(spec):
        raise ValueError("unlabelled connector in present contract")
    for ref, (side, angle, title, nets) in spec.items():
        check_row(board, ref, angle, nets)
        # The occupied corridor on the north side of Wet J4 is smaller
        # than the 30 mil label. Rotate on the inner right flank and number
        # pins explicitly instead of pretending east-pointing text is pin order.
        if board.number == 2 and ref == "J4":
            side, angle, title = "east", 90, "WATER 1:3V 2:ADC"
        if board.number == 2 and ref == "J2":
            # South flank: retain numbering when it cannot follow the pad row.
            side, angle, title = "south", 0, "UART 1:3V 2:G 3:TX 4:RX"
        key = "port:"+ref
        picks = []
        for gap in (15, 10, 20, 28, 36, 44, 52, 60, 68, 76):
            picks.extend(board.flank(key, board.bodies[ref], title, 30, 5, (side,), (angle,),
                                     gap, overlap=0.4*len(title)*15, base_rank=abs(15-gap)))
        marks[key] = sorted(picks, key=lambda z: z.rank)
    key = "rf"
    marks[key] = []
    for gap in (15, 25, 40, 55, 85, 105, 125):
        for side, angle in (("south", 0), ("west", 90), ("east", 90)):
            marks[key] += board.flank(key, board.rf, "RF KEEP-OUT", 30, 5, (side,), (angle,),
                                      gap, overlap=50, base_rank=gap)
    return marks



# Open annulus facing away from the neighbouring pin(s). Radius and start/end are in
# native mil / mathematical degrees. Trim to respect the actual mask, not the net name.
PROBES = {
    1: (("TP_CORE_3V3", "3V3", "R26", "1", 55, 45, 315),
        ("TP_CORE_VSYS", "VSYS", "Q1", "3", 93, 55, 305),
        ("TP_CORE_VREF", "VREF_DIV", "R16", "2", 55, 225, 495)),
    2: (("TP_WET_3V3", "3V3", "R6", "1", 55, 135, 405),),
    3: (("TP_PAGER_3V3", "3V3", "R7", "1", 55, 205, 410),),
}


def targets(board: Board):
    from math import sin, cos, radians
    old = {name: (net, x, y) for name, net, x, y in board.raw["targets"]}
    specs = PROBES[board.number]
    if set(old) != {s[0] for s in specs}:
        raise ValueError("probe inventory mismatch")
    result = {}
    for label, net, ref, pin, r, begin, end in specs:
        candidates = [(k, p) for k, p in board.raw["pads"].items()
                      if p["ref"] == ref and p["pin"] == pin]
        if len(candidates) != 1 or candidates[0][1]["net"] != net or old[label][0] != net:
            raise ValueError(f"{label}: mismatched pad measurement")
        uid, p = candidates[0]
        x, y = p["center"]
        nearest = min(hypot(b["center"][0]-x, b["center"][1]-y)
                      for k, b in board.raw["pads"].items() if k != uid)
        if nearest <= r + 4 or end-begin < 200 or end-begin > 360:
            raise ValueError(f"{label}: ambiguous target")
        points = [(round(x+r*cos(radians(a)), 1), round(y+r*sin(radians(a)), 1))
                  for a in range(begin, end+1, 5)]
        edges = [_grow((min(a, u), min(b, v), max(a, u), max(b, v)), 2.5)
                 for (a, b), (u, v) in zip(points, points[1:])]
        if not all(board.free(rect) for rect in edges):
            raise ValueError(f"{label}: ink intersects reserved area")
        for j, rect in enumerate(edges):
            board.blocks[f"probe:{label}:{j}"] = _grow(rect, TEXT_GAP)
        result[label] = dict(pad_id=uid, ref=ref, pin=pin, net=net,
                             center_mil=[x, y], center_mm=[x*MM, y*MM],
                             legacy_mm=list(old[label][1:]), layer=3, line_width=5,
                             radius=r, start_deg=begin, end_deg=end, points=points,
                             nearest_other_center_mil=nearest)
    return result



BANNERS = {
    1: "CareMesh Pro · CareCore-Hub V2.0",
    2: "CareSentinel-Wet V2.0",
    3: "CareMesh Pro · CarePager-Mate V2.0",
}
SIGNATURE = "Wish2Care Open Hardware · SELV <=5V"


def plate(board: Board, x: float, y: float, *, subtitle=None, badge=None) -> list[Mark]:
    """Use an unoccupied copper field; the smaller Wet board has a separate brand."""
    if subtitle is None:
        subtitle = (x, y-63)
    marks = [Mark("plate", BANNERS[board.number], x, y, 0, 55, 8, "banner", 0),
             Mark("subtitle", SIGNATURE, *subtitle, 0, 32, 6, "banner", 0)]
    if board.number == 2:
        if badge is None:
            raise ValueError("separate CareMesh mark required")
        marks.append(Mark("badge", "CareMesh Pro", *badge, 0, 55, 8, "banner", 0))
    return marks


def place_anchors(board, heading, points):
    for mark in heading:
        if not board.free(mark.ink):
            raise ValueError(f"{mark.key}: occupied title")
        board.blocks[mark.key] = _grow(mark.ink, TEXT_GAP)
    options = {"ref:"+k: v for k, v in board.references().items()}
    options.update(legends(board))
    for label, meta in points.items():
        key = "probe-caption:"+label
        text = label.rsplit("_", 1)[1]
        x, y = meta["center_mil"]
        r = meta["radius"]
        picks = []
        for gap in (10, 20, 32, 48):
            picks.extend(board.flank(key, _around(x, y, 2*r, 2*r), text, 30, 5,
                                     ORIENTATIONS, (0, 90), gap, overlap=20, base_rank=gap))
        options[key] = sorted(picks, key=lambda a: a.rank)
    return options


def choose(options: dict[str, list[Mark]], visit_limit=20000) -> dict[str, Mark]:
    """Fail closed if no collision-free assignment exists within this search."""
    items = {}
    for k, vals in options.items():
        if not vals:
            raise ValueError(f"{k}: no available placement")
        if any(m.key != k for m in vals):
            raise ValueError("label mismatch")
        items[k] = [(m, m.ink) for m in vals]
    steps = 0

    def walk(remain):
        nonlocal steps
        if not remain:
            return {}
        steps += 1
        if steps > visit_limit:
            raise ValueError("placement search exhausted")
        # Pin legends and probe captions have fewer acceptable orientations.
        key = min(remain, key=lambda k: (len(remain[k]) if len(remain[k]) < 4 else 4,
                                         k.startswith("ref:"), len(remain[k]), k))
        for mark, rect in remain[key]:
            sub = {}
            for token, choices in remain.items():
                if token == key:
                    continue
                legal = [p for p in choices if not _cross(rect, p[1], TEXT_GAP)]
                if not legal:
                    break
                sub[token] = legal
            else:
                solved = walk(sub)
                if solved is not None:
                    solved[key] = mark
                    return solved
        return None

    solved = walk(items)
    if solved is None:
        raise ValueError("no complete assignment")
    return solved



ANCHORS = {1: ((2342.5, 1156), None, None),
           2: ((660, 1598), (600, 780), (1865, 280)),
           3: ((880, 215), None, None)}


def plan(raw):
    """Return an unapplied plan. Copper and actual glyphs require separate checks."""
    board = Board(raw)
    points = targets(board)
    start, sub, badge = ANCHORS[board.number]
    headers = plate(board, *start, subtitle=sub, badge=badge)
    selected = choose(place_anchors(board, headers, points))
    selected.update({t.key: t for t in headers})
    return selected, points



def build_plan(raw: dict) -> dict:
    """Return IDs and expected physical rectangles; no API side effects."""
    from dataclasses import asdict
    selected, probes = plan(raw)
    number = raw["number"]
    prior = {"plate": 0, "rf": 1, "subtitle": 2}
    if number not in (1, 2, 3):
        raise ValueError("unverified board")
    if set(raw["silk"]) != {f"SILK_PCB{number}_{n}" for n in prior.values()}:
        raise ValueError("unexpected standalone texts; will not replace")
    if not all(s["layerId"] == 3 and s["fontSize"] == 1.4 and s["strokeWidth"] == 0.15
               and not s["locked"] for s in raw["silk"].values()):
        raise ValueError("legacy text is not the known trial")
    output = {}
    for key, m in sorted(selected.items()):
        ident = None
        if key.startswith("ref:"):
            ident, prev = raw["refs"][m.text]
            if not (prev["value"] == m.text and prev["key"] == "Designator" and
                    prev["layerId"] == 3 and not prev["locked"] and
                    prev["valueVisible"] and not prev["keyVisible"] and
                    prev["fontSize"] == m.height and prev["strokeWidth"] == m.stroke and
                    prev["origin"] == "CENTER_MIDDLE" and prev["fontFamily"] == FONT):
                raise ValueError(f"{m.text}: unexpected or hidden designator")
            action = "position-reference"
        elif key in prior:
            ident = f"SILK_PCB{number}_{prior[key]}"
            action = "replace-legacy"
        else:
            action = "add-label"
        width, height = dimensions(m.text, m.height, m.rotation)
        output[key] = dict(asdict(m), ink_mil=m.ink, native_id=ident,
                           bbox_mil=_around(m.x, m.y, width, height),
                           layer=3, action=action, font=FONT, align=5)
    if len({a["native_id"] for a in output.values() if a["native_id"]}) != len(raw["refs"])+3:
        raise ValueError("duplicate or missing target identity")
    return {"version": 1, "for_fabrication": False, "applied": False,
            "source_sha256": raw["pcb_sha"], "board": number, "units": "mil",
            "labels": output, "probe_markers": probes,
            "probe_scope": "Existing named component lands only; no new pad, no physical probeability claim."}
