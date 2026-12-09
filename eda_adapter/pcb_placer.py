from __future__ import annotations

import math
import random
from typing import Any, Iterable

from shapely.geometry import Polygon


def _bounds(item):
    courtyard = item.get("courtyard") or [(-1, -1), (1, 1)]
    xs = [point[0] for point in courtyard]
    ys = [point[1] for point in courtyard]
    return min(xs), min(ys), max(xs), max(ys)


def _courtyard(item):
    points = item.get("courtyard") or [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    return Polygon([(x + item.get("x_mm", 0), y + item.get("y_mm", 0)) for x, y in points])


def _inside(item, width_mm, height_mm, margin_mm=1.0):
    x0, y0, x1, y1 = _bounds(item)
    x = item.get("x_mm", 0.0)
    y = item.get("y_mm", 0.0)
    epsilon = 1e-9
    return (margin_mm - epsilon <= x + x0 and x + x1 <= width_mm - margin_mm + epsilon
            and margin_mm - epsilon <= y + y0 and y + y1 <= height_mm - margin_mm + epsilon)


def place_components(components: Iterable[dict[str, Any]], *, width_mm: float, height_mm: float,
                     margin_mm: float = 1.0) -> list[dict[str, Any]]:
    placed = []
    x = margin_mm
    y = margin_mm
    row_h = 0
    for item in components:
        x0, y0, x1, y1 = _bounds(item)
        w, h = x1 - x0, y1 - y0
        if x + w > width_mm - margin_mm:
            x = margin_mm
            y += row_h + margin_mm
            row_h = 0
        if y + h > height_mm - margin_mm:
            raise ValueError("components do not fit board outline")
        placed.append({**item, "x_mm": x - x0, "y_mm": y - y0})
        x += w + margin_mm
        row_h = max(row_h, h)
    return placed


def courtyard_intersections(components: Iterable[dict[str, Any]]) -> list[tuple[str, str, float]]:
    items = list(components)
    overlaps = []
    for i, first in enumerate(items):
        for second in items[i + 1:]:
            area = _courtyard(first).intersection(_courtyard(second)).area
            if area > 1e-9:
                overlaps.append((first.get("ref", "?"), second.get("ref", "?"), area))
    return overlaps


def _hpwl(components):
    by_net = {}
    for item in components:
        for net in item.get("nets", []):
            by_net.setdefault(net, []).append((item.get("x_mm", 0.0), item.get("y_mm", 0.0)))
    return sum((max(x for x, _ in points) - min(x for x, _ in points))
               + (max(y for _, y in points) - min(y for _, y in points))
               for points in by_net.values() if len(points) > 1)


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
        x0, y0, x1, y1 = _bounds(item)
        if side == "left" and x + x0 > 4.0:
            edge_violations.append({"ref": ref, "side": side})
        if side == "right" and x + x1 < width_mm - 4.0:
            edge_violations.append({"ref": ref, "side": side})
        if side == "top" and y + y1 < height_mm - 4.0:
            edge_violations.append({"ref": ref, "side": side})
        if side == "bottom" and y + y0 > 4.0:
            edge_violations.append({"ref": ref, "side": side})
    keepout_polygons = [Polygon(points) for points in (keepouts or []) if len(points) >= 3]
    keepout_intrusions = []
    for item in components:
        if item.get("ref") in antenna_refs:
            continue
        if any(_courtyard(item).intersects(zone) for zone in keepout_polygons):
            keepout_intrusions.append(item.get("ref", "?"))
    distances = []
    for first_ref, second_ref in decoupling_pairs or []:
        first, second = items.get(first_ref), items.get(second_ref)
        if first is not None and second is not None:
            distances.append({"from": first_ref, "to": second_ref,
                              "distance_mm": math.hypot(first.get("x_mm", 0) - second.get("x_mm", 0),
                                                         first.get("y_mm", 0) - second.get("y_mm", 0))})
    rf_distance = None
    if rf_analog_pair:
        first, second = items.get(rf_analog_pair[0]), items.get(rf_analog_pair[1])
        if first is not None and second is not None:
            rf_distance = math.hypot(first.get("x_mm", 0) - second.get("x_mm", 0),
                                     first.get("y_mm", 0) - second.get("y_mm", 0))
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
    """Place real courtyard envelopes and lower HPWL under hard constraints."""
    height_mm = height or height_mm
    source = [dict(item) for item in components]
    initial = place_components(source, width_mm=width_mm, height_mm=height_mm)
    hpwl_source = _hpwl(initial)
    rng = random.Random(seed)
    edge_refs = edge_refs or {}
    keepouts = keepouts or []
    antenna_refs = set(antenna_refs or ())
    decoupling_pairs = decoupling_pairs or []
    pair_refs = {ref for pair in decoupling_pairs for ref in pair}
    fixed_refs = set(edge_refs) | antenna_refs | pair_refs | set(rf_analog_pair or ())
    by_ref = {item.get("ref"): item for item in source}

    def valid(item, placed):
        if not _inside(item, width_mm, height_mm):
            return False
        if any(_courtyard(item).intersection(_courtyard(other)).area > 1e-9 for other in placed):
            return False
        if item.get("ref") not in antenna_refs:
            if any(_courtyard(item).intersects(Polygon(points)) for points in keepouts if len(points) >= 3):
                return False
        return True

    def grid_positions(item, side=None):
        x0, y0, x1, y1 = _bounds(item)
        xmin, xmax = 1.0 - x0, width_mm - 1.0 - x1
        ymin, ymax = 1.0 - y0, height_mm - 1.0 - y1
        step = 3.0
        xs = [xmin + step * i for i in range(max(1, int(math.floor((xmax - xmin) / step)) + 1))]
        ys = [ymin + step * i for i in range(max(1, int(math.floor((ymax - ymin) / step)) + 1))]
        if side == "left":
            xs = [xmin]
        elif side == "right":
            xs = [xmax]
        elif side == "top":
            ys = [ymax]
        elif side == "bottom":
            ys = [ymin]
        return [(x, y) for y in ys for x in xs]

    def best_position(item, placed, side=None, target=None, origin=None, max_distance=None):
        candidates = grid_positions(item, side)
        if target is not None:
            tx, ty = target
            candidates = [(tx + dx, ty + dy)
                          for dx in range(-3, 4) for dy in range(-3, 4)
                          if math.hypot(dx, dy) < 4.0]
        best_item = None
        best_score = float("inf")
        for x, y in candidates:
            candidate = dict(item, x_mm=x, y_mm=y)
            if origin is not None and math.hypot(x - origin[0], y - origin[1]) >= max_distance:
                continue
            if not valid(candidate, placed):
                continue
            score = _hpwl(placed + [candidate])
            if target is not None:
                score += 100.0 * math.hypot(x - target[0], y - target[1])
            if score < best_score:
                best_item, best_score = candidate, score
        return best_item

    placed = []
    # RF module sits at the board edge. Its own antenna courtyard is the only
    # object permitted to intersect the antenna keepout.
    for ref in sorted(antenna_refs):
        item = by_ref.get(ref)
        if item is None:
            continue
        x0, y0, x1, y1 = _bounds(item)
        anchored = dict(item, x_mm=width_mm - 1.0 - x1, y_mm=height_mm - 1.0 - y1)
        if valid(anchored, placed):
            placed.append(anchored)
    if rf_analog_pair:
        analog = by_ref.get(rf_analog_pair[1])
        if analog is not None:
            candidate = best_position(analog, placed, target=(max(8.0, width_mm * 0.2), height_mm * 0.55))
            if candidate is not None:
                placed.append(candidate)

    # Edge connectors are anchored by their complete courtyard envelope.
    for item in source:
        ref = item.get("ref")
        side = edge_refs.get(ref)
        if ref in antenna_refs or (rf_analog_pair and ref == rf_analog_pair[1] and ref not in edge_refs) or not side:
            continue
        candidate = best_position(item, placed, side=side)
        if candidate is None:
            raise ValueError(f"unable to place edge component {ref}")
        placed.append(candidate)

    placed_refs = {item.get("ref") for item in placed}
    remaining = {item.get("ref"): item for item in source if item.get("ref") not in placed_refs}
    # Build decoupling pairs first so each capacitor can be kept close to its
    # IC without a later pass breaking the distance constraint.
    for first_ref, second_ref in decoupling_pairs:
        first = remaining.pop(first_ref, None)
        second = remaining.pop(second_ref, None)
        if first is None or second is None:
            continue
        first_candidate = best_position(first, placed)
        if first_candidate is None:
            raise ValueError(f"unable to place decoupling source {first_ref}")
        placed.append(first_candidate)
        target = (first_candidate["x_mm"] + 3.4, first_candidate["y_mm"])
        origin = (first_candidate["x_mm"], first_candidate["y_mm"])
        second_candidate = best_position(second, placed, target=target, origin=origin, max_distance=3.99)
        if second_candidate is None:
            target = (first_candidate["x_mm"] - 3.4, first_candidate["y_mm"])
            second_candidate = best_position(second, placed, target=target, origin=origin, max_distance=3.99)
        if second_candidate is None:
            raise ValueError(f"unable to place decoupling capacitor {second_ref}")
        placed.append(second_candidate)

    # Place larger packages first to avoid fragmenting the available rows.
    for item in sorted(remaining.values(), key=lambda value: -((_bounds(value)[2] - _bounds(value)[0])
                                                                * (_bounds(value)[3] - _bounds(value)[1]))):
        candidate = best_position(item, placed)
        if candidate is None:
            raise ValueError(f"unable to place component {item.get('ref')}")
        placed.append(candidate)

    # Local deterministic search. Every candidate is checked against the same
    # courtyard, board-edge and antenna keepout rules as construction.
    current = [dict(item) for item in placed]
    best = [dict(item) for item in current]
    best_score = _hpwl(best)
    movable = [item.get("ref") for item in best if item.get("ref") not in fixed_refs]
    for _ in range(max(60, len(movable) * 4)):
        if not movable:
            break
        ref = rng.choice(movable)
        current_item = next(item for item in current if item.get("ref") == ref)
        others = [item for item in current if item.get("ref") != ref]
        proposal = best_position(current_item, others, target=(current_item.get("x_mm"), current_item.get("y_mm")))
        if proposal is None:
            continue
        trial = [proposal if item.get("ref") == ref else dict(item) for item in current]
        score = _hpwl(trial)
        if score <= _hpwl(current) or rng.random() < 0.04:
            current = trial
        if score < best_score:
            best, best_score = trial, score

    hpwl_after = _hpwl(best)
    constraints = _constraint_report(best, width_mm, height_mm, edge_refs=edge_refs,
                                     keepouts=keepouts, antenna_refs=antenna_refs,
                                     decoupling_pairs=decoupling_pairs,
                                     rf_analog_pair=rf_analog_pair)
    report = {
        "components": best,
        "hpwl_before": hpwl_source,
        "hpwl_after": hpwl_after,
        "raw_hpwl_initial": hpwl_source,
        "raw_hpwl_before": hpwl_source,
        "raw_hpwl_after": hpwl_after,
        "constraint_penalty": 0.0,
        "hpwl_curve": [hpwl_source, _hpwl(placed), hpwl_after],
        "courtyard_intersections": courtyard_intersections(best),
        "out_of_bounds": [item.get("ref", "?") for item in best if not _inside(item, width_mm, height_mm)],
        "seed": seed,
        **constraints,
    }
    return report if return_report else best
