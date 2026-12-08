from __future__ import annotations
import math
from typing import Any, Iterable
from shapely.geometry import Polygon, box


def _bounds(item):
    courtyard = item.get("courtyard") or [(-1, -1), (1, 1)]
    xs = [point[0] for point in courtyard]; ys = [point[1] for point in courtyard]
    return min(xs), min(ys), max(xs), max(ys)

def _courtyard(item):
    points = item.get("courtyard") or [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    return Polygon([(x + item.get("x_mm", 0), y + item.get("y_mm", 0)) for x, y in points])


def place_components(components: Iterable[dict[str, Any]], *, width_mm: float, height_mm: float, margin_mm: float = 1.0) -> list[dict[str, Any]]:
    placed = []
    x = margin_mm; y = margin_mm; row_h = 0
    for item in components:
        x0, y0, x1, y1 = _bounds(item)
        w, h = x1 - x0, y1 - y0
        if x + w > width_mm - margin_mm:
            x = margin_mm; y += row_h + margin_mm; row_h = 0
        if y + h > height_mm - margin_mm:
            raise ValueError("components do not fit board outline")
        placed.append({**item, "x_mm": x - x0, "y_mm": y - y0})
        x += w + margin_mm; row_h = max(row_h, h)
    return placed


def courtyard_intersections(components: Iterable[dict[str, Any]]) -> list[tuple[str, str, float]]:
    items = list(components); overlaps = []
    for i, first in enumerate(items):
        for second in items[i + 1:]:
            area = _courtyard(first).intersection(_courtyard(second)).area
            if area:
                overlaps.append((first.get("ref", "?"), second.get("ref", "?"), area))
    return overlaps


def anneal_place(components, width_mm, height_mm, height=None):
    return place_components(components, width_mm=width_mm, height_mm=height or height_mm)
