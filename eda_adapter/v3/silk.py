"""Place centered top-silk designators on an M3 layout, in absolute y-up mil."""
from __future__ import annotations

from math import ceil, floor, hypot, sqrt

from eda_adapter.industrial_silkscreen import (
    EDGE_GAP, INK_TO_PAD, REF_STROKE, TEXT_GAP, Mark, choose, dimensions,
)


def _rows(layout, dx, dy):
    """Free X intervals for a text center, including narrow off-grid slots.

    Expand each obstacle by the ink's half-extents. The free intervals change
    at rectangle boundaries. Also sample the preferred row of each part and
    the tangents of circular mounting exclusions. Snap away from obstacles.
    """
    left = ceil(10 * (EDGE_GAP + dx))
    right = floor(10 * (layout['width'] - EDGE_GAP - dx))
    bottom = ceil(10 * (EDGE_GAP + dy))
    top = floor(10 * (layout['height'] - EDGE_GAP - dy))
    tracks = {bottom, top}
    blocked = []
    for x0, y0, x1, y1 in (*layout['courtyards'].values(), *layout['keepouts']):
        low = floor(10 * (y0 - dy - INK_TO_PAD))
        high = ceil(10 * (y1 + dy + INK_TO_PAD))
        tracks.update((low, high, round(5 * (y0 + y1))))
        blocked.append((low, high, floor(10 * (x0 - dx - INK_TO_PAD)),
                        ceil(10 * (x1 + dx + INK_TO_PAD))))
    radius = layout['hole_keepout_radius']
    for _, cy in layout['holes']:
        tracks.update((floor(10 * (cy - radius - dy)), ceil(10 * (cy + radius + dy))))

    for tick in sorted(tracks):
        if not bottom <= tick <= top:
            continue
        y = tick / 10
        spans = [(a, b) for low, high, a, b in blocked if low < tick < high]
        for cx, cy in layout['holes']:
            distance = max(0, abs(y - cy) - dy)
            if distance < radius:
                reach = dx + sqrt(radius * radius - distance * distance)
                spans.append((floor(10 * (cx - reach)), ceil(10 * (cx + reach))))
        start = left
        for a, b in sorted(spans):
            if a >= right:
                break
            if start <= a:
                yield start / 10, a / 10, y
            start = max(start, b)
        if start <= right:
            yield start / 10, right / 10, y


def _options(ref, layout, rows):
    x0, y0, x1, y1 = layout['courtyards'][ref]
    cx, cy = round((x0 + x1) / 2, 1), round((y0 + y1) / 2, 1)
    picks = []
    for size in (36, 32):
        width, height = dimensions(ref, size, 0)
        # A two-character label in the calibrated font has a square envelope.
        for angle in ((0,) if width == height else (0, 90)):
            w, h = (height, width) if angle else (width, height)
            dx, dy = (w + REF_STROKE) / 2, (h + REF_STROKE) / 2
            if (dx, dy) not in rows:
                rows[dx, dy] = tuple(_rows(layout, dx, dy))
            for left, right, y in rows[dx, dy]:
                x = min(right, max(left, cx))
                # Leave room to slide a label along the same flank if another
                # reference needs the nearest position in a shared corridor.
                pitch = 2 * dx + ceil(TEXT_GAP)
                positions = {x}
                if left < x and x >= x0:
                    positions.add(max(left, round(x - pitch, 1)))
                    if left + pitch <= right:
                        positions.add(round(left + pitch, 1))
                if right > x and x <= x1:
                    positions.add(min(right, round(x + pitch, 1)))
                    if right - pitch >= left:
                        positions.add(round(right - pitch, 1))
                for px in positions:
                    gap_x = max(x0 - px - dx, px - dx - x1, 0)
                    gap_y = max(y0 - y - dy, y - dy - y1, 0)
                    vertical = gap_y >= gap_x
                    side = ('north' if y > cy else 'south') if vertical else ('east' if px > cx else 'west')
                    shift = abs(px - cx) if vertical else abs(y - cy)
                    rank = (hypot(gap_x, gap_y) + shift / 3 + (36 - size)
                            + (6 if angle else 0) + (0 if side == 'north' else 1))
                    picks.append(Mark(ref, ref, px, y, angle, size, REF_STROKE, side, rank))
    return sorted(picks, key=lambda m: (m.rank, m.rotation, -m.height, m.x, m.y))


def plan_silk(parts: dict[str, dict], layout: dict) -> dict[str, dict]:
    """Plan all visible reference values or fail before any native edits.

    Use industrial_silkscreen.FONT, center alignment and a 6 mil stroke.
    Courtyards include existing footprint silk, pads and body outlines.
    """
    if parts.keys() != layout['courtyards'].keys():
        raise ValueError('silk: fitted references and courtyards disagree')
    rows = {}
    selected = choose({ref: _options(ref, layout, rows) for ref in sorted(parts)})
    return {ref: dict(x=m.x, y=m.y, angle=m.rotation, size=m.height)
            for ref, m in sorted(selected.items())}
