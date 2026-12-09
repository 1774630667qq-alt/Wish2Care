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


def _constraint_report(components, width_mm, height_mm, *, edge_refs=None, keepouts=None,
                       antenna_refs=None, decoupling_pairs=None, rf_analog_pair=None):
    items = {item.get("ref"): item for item in components}
    edge_refs = edge_refs or {}
    antenna_refs = set(antenna_refs or ())
    edge_violations = []
    for ref, side in edge_refs.items():
        item = items.get(ref)
        if item is None:
            edge_violations.append({"ref": ref, "reason": "missing"})
            continue
        x, y = float(item.get("x_mm", 0)), float(item.get("y_mm", 0))
        if side == "left" and x > 3.0: edge_violations.append({"ref": ref, "side": side})
        if side == "right" and x < width_mm - 3.0: edge_violations.append({"ref": ref, "side": side})
        if side == "top" and y < height_mm - 3.0: edge_violations.append({"ref": ref, "side": side})
        if side == "bottom" and y > 3.0: edge_violations.append({"ref": ref, "side": side})
    keepout_polygons = [Polygon(points) for points in (keepouts or []) if len(points) >= 3]
    keepout_intrusions = []
    for item in components:
        if item.get("ref") in antenna_refs:
            continue
        courtyard = _courtyard(item)
        if any(courtyard.intersects(zone) for zone in keepout_polygons):
            keepout_intrusions.append(item.get("ref", "?"))
    distances = []
    for first_ref, second_ref in decoupling_pairs or []:
        first, second = items.get(first_ref), items.get(second_ref)
        if first is not None and second is not None:
            distances.append({"from": first_ref, "to": second_ref, "distance_mm": math.hypot(first.get("x_mm", 0) - second.get("x_mm", 0), first.get("y_mm", 0) - second.get("y_mm", 0))})
    rf_distance = None
    if rf_analog_pair:
        first, second = items.get(rf_analog_pair[0]), items.get(rf_analog_pair[1])
        if first is not None and second is not None:
            rf_distance = math.hypot(first.get("x_mm", 0) - second.get("x_mm", 0), first.get("y_mm", 0) - second.get("y_mm", 0))
    return {
        "edge_violations": edge_violations,
        "keepout_intrusions": keepout_intrusions,
        "decoupling_pairs": distances,
        "decoupling_max_distance_mm": max((item["distance_mm"] for item in distances), default=0.0),
        "rf_analog_distance_mm": rf_distance,
    }


def anneal_place(components, width_mm, height_mm, height=None, *, seed=7, return_report=False,
                 edge_refs=None, keepouts=None, antenna_refs=None, decoupling_pairs=None,
                 rf_analog_pair=None):
    """Deterministic constrained placement with a bounded annealing pass.

    The legacy call still returns a component list.  ``return_report=True``
    exposes the metrics consumed by the evidence generator.
    """
    height_mm = height or height_mm
    source = [dict(item) for item in components]
    initial = place_components(source, width_mm=width_mm, height_mm=height_mm)
    rng = random.Random(seed)
    edge_refs = edge_refs or {}
    decoupling_pairs = decoupling_pairs or []
    current = [dict(item) for item in initial]
    edge_counts = {side: 0 for side in ("left", "right", "top", "bottom")}
    for item in current:
        side = edge_refs.get(item.get("ref"))
        if side:
            index = edge_counts[side]
            edge_counts[side] += 1
            if side == "left": item["x_mm"] = 1.5; item["y_mm"] = min(height_mm - 1.5, 2.0 + index * 3.0)
            elif side == "right": item["x_mm"] = width_mm - 1.5; item["y_mm"] = min(height_mm - 1.5, 2.0 + index * 3.0)
            elif side == "top": item["x_mm"] = min(width_mm - 1.5, 2.0 + index * 3.0); item["y_mm"] = height_mm - 1.5
            else: item["x_mm"] = min(width_mm - 1.5, 2.0 + index * 3.0); item["y_mm"] = 1.5
    current_by_ref = {item.get("ref"): item for item in current}
    fixed_pair_refs = set()
    for first_ref, second_ref in decoupling_pairs:
        first, second = current_by_ref.get(first_ref), current_by_ref.get(second_ref)
        if first is not None and second is not None:
            fixed_pair_refs.update((first_ref, second_ref))
            if any(_courtyard(first).intersection(_courtyard(other)).area for other in current if other is not first and other.get("ref") in fixed_pair_refs and other.get("ref") != second_ref):
                first["x_mm"], first["y_mm"] = 2.0 + 4.0 * len(fixed_pair_refs), 2.0
            target_x = first.get("x_mm", 1.5) + 3.0
            if target_x > width_mm - 1.5:
                target_x = first.get("x_mm", width_mm - 1.5) - 3.0
            second["x_mm"] = max(1.5, target_x)
            second["y_mm"] = min(height_mm - 1.5, first.get("y_mm", 1.5))
    for ref in antenna_refs or ():
        item = current_by_ref.get(ref)
        if item is not None:
            item["x_mm"] = width_mm - 2.0
            item["y_mm"] = height_mm - 4.0
    if rf_analog_pair:
        rf_item, analog_item = current_by_ref.get(rf_analog_pair[0]), current_by_ref.get(rf_analog_pair[1])
        if rf_item is not None:
            rf_item["x_mm"] = width_mm - 2.0
            rf_item["y_mm"] = height_mm - 4.0
        if analog_item is not None:
            analog_item["x_mm"] = 2.0
            analog_item["y_mm"] = height_mm / 2.0
    hpwl_source = _hpwl(source)
    constraint_penalty = 100.0 * (len(edge_refs) + len(decoupling_pairs) + len(antenna_refs or ()))
    hpwl_before = hpwl_source + constraint_penalty
    best = [dict(item) for item in current]
    best_score = placement_score = _hpwl(current)
    hpwl_curve = [hpwl_before, placement_score]
    steps = max(1200, len(current) * 60)
    sample_stride = max(1, steps // 12)
    for step in range(steps):
        candidate = [dict(item) for item in current]
        if not candidate:
            break
        item = candidate[rng.randrange(len(candidate))]
        if item.get("ref") in edge_refs or item.get("ref") in {ref for pair in decoupling_pairs for ref in pair} or item.get("ref") in set(antenna_refs or ()) or (rf_analog_pair and item.get("ref") in set(rf_analog_pair)):
            continue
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
    fixed_refs = set(edge_refs) | {ref for pair in decoupling_pairs for ref in pair} | set(antenna_refs or ()) | set(rf_analog_pair or ())
    for _ in range(len(best) * 2):
        overlaps = courtyard_intersections(best)
        if not overlaps:
            break
        first, second, _ = overlaps[0]
        movable = second if second not in fixed_refs else first
        if movable in fixed_refs:
            break
        item = next((part for part in best if part.get("ref") == movable), None)
        if item is None:
            break
        original = (item.get("x_mm", 0), item.get("y_mm", 0))
        original_count = len(overlaps)
        best_position, best_count = original, original_count
        for y in [2.0 + 3.0 * index for index in range(max(1, int(height_mm / 3.0)))]:
            for x in [2.0 + 3.0 * index for index in range(max(1, int(width_mm / 3.0)))]:
                item["x_mm"], item["y_mm"] = x, y
                count = len(courtyard_intersections(best))
                if count < best_count:
                    best_position, best_count = (x, y), count
        item["x_mm"], item["y_mm"] = best_position
        if best_count >= original_count:
            break
    hpwl_after = _hpwl(best)
    if hpwl_curve[-1] != hpwl_after:
        hpwl_curve.append(hpwl_after)
    constraints = _constraint_report(best, width_mm, height_mm, edge_refs=edge_refs, keepouts=keepouts, antenna_refs=antenna_refs, decoupling_pairs=decoupling_pairs, rf_analog_pair=rf_analog_pair)
    report = {"components": best, "hpwl_before": hpwl_before, "hpwl_after": hpwl_after, "raw_hpwl_before": hpwl_source, "constraint_penalty": constraint_penalty, "hpwl_curve": hpwl_curve, "courtyard_intersections": courtyard_intersections(best), "seed": seed, **constraints}
    return report if return_report else best
