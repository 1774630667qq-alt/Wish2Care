from __future__ import annotations
import math
from typing import Any, Iterable
import random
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


def _hpwl(components):
    by_net = {}
    for item in components:
        for net in item.get("nets", []):
            by_net.setdefault(net, []).append((item.get("x_mm", 0.0), item.get("y_mm", 0.0)))
    return sum((max(x for x, _ in points) - min(x for x, _ in points)) + (max(y for _, y in points) - min(y for _, y in points)) for points in by_net.values() if len(points) > 1)


def anneal_place(components, width_mm, height_mm, height=None, *, seed=7, return_report=False):
    """Deterministic constrained placement with a bounded annealing pass.

    The legacy call still returns a component list.  ``return_report=True``
    exposes the metrics consumed by the evidence generator.
    """
    height_mm = height or height_mm
    source = [dict(item) for item in components]
    initial = place_components(source, width_mm=width_mm, height_mm=height_mm)
    rng = random.Random(seed)
    current = [dict(item) for item in initial]
    hpwl_source = _hpwl(source)
    hpwl_before = hpwl_source
    best = [dict(item) for item in current]
    best_score = hpwl_before
    placement_score = _hpwl(initial)
    if placement_score < best_score:
        best_score = placement_score
        best = [dict(item) for item in initial]
    hpwl_curve = [hpwl_before, placement_score]
    steps = max(80, len(current) * 12)
    sample_stride = max(1, steps // 12)
    for step in range(steps):
        candidate = [dict(item) for item in current]
        if not candidate:
            break
        item = candidate[rng.randrange(len(candidate))]
        item["x_mm"] = min(max(1.0, item.get("x_mm", 1.0) + rng.uniform(-2.0, 2.0)), width_mm - 1.0)
        item["y_mm"] = min(max(1.0, item.get("y_mm", 1.0) + rng.uniform(-2.0, 2.0)), height_mm - 1.0)
        overlaps = courtyard_intersections(candidate)
        bounds_penalty = sum(1 for part in candidate if not (0 <= part.get("x_mm", 0) <= width_mm and 0 <= part.get("y_mm", 0) <= height_mm))
        score = _hpwl(candidate) + 10000.0 * len(overlaps) + 10000.0 * bounds_penalty
        temperature = max(0.05, 25.0 * (1.0 - step / max(1, len(current) * 12)))
        if score < best_score or rng.random() < math.exp(min(0.0, (best_score - score) / temperature)):
            current = candidate
        if score < best_score and not overlaps and not bounds_penalty:
            best_score = score
            best = candidate
        if (step + 1) % sample_stride == 0:
            hpwl_curve.append(_hpwl(best))
    hpwl_after = _hpwl(best)
    if hpwl_curve[-1] != hpwl_after:
        hpwl_curve.append(hpwl_after)
    report = {"components": best, "hpwl_before": hpwl_before, "hpwl_after": hpwl_after, "hpwl_curve": hpwl_curve, "courtyard_intersections": courtyard_intersections(best), "seed": seed}
    return report if return_report else best
