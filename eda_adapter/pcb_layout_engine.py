"""Geometry source of truth for the three CareMesh Pro boards."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# Native 4.1.126 footprint origins (mm, counterclockwise degrees), after M3 and 0.1 mil alignment.
# USB-C and PJ-327F point toward -X and -Y. XH mates vertically (+Z).
BOARD_GEOMETRY: dict[str, dict[str, Any]] = {
    "PCB1": {
        "name": "CareCore-Hub", "width_mm": 85.0, "height_mm": 60.0,
        "rf_keepout": [58.0, 52.0, 76.0, 59.5],
        "anchors": {
            "J1": [4.89966, 14.00048, 270],
            "J2": [5.5499, 28.00096, 90],
            "J4": [5.5499, 42.99966, 90],
            "J5": [24.00046, 6.25094, 180],
            "J6": [42.99966, 5.84962, 0],
            "J7": [61.99886, 5.84962, 0],
            "J8": [19.99996, 54.09946, 180],
            "J3": [39.99992, 54.09946, 180],
            "U3": [68.90004, 40.85082, 0],
            "SW1": [42.99966, 29.99994, 0],
            "LED1": [35.99942, 41.00068, 0],
            "LED2": [49.9999, 41.00068, 0],
            "BZ1": [68.00088, 19.99996, 0],
            "U1": [17.5006, 21.00072, 0],
            "U2": [21.99894, 31.99892, 0],
            "U5": [27.0002, 16.79956, 0],
            "U4": [18.49882, 42.99966, 0],
        },
    },
    "PCB2": {
        "name": "CareSentinel-Wet", "width_mm": 55.0, "height_mm": 42.0,
        "rf_keepout": [28.0, 34.0, 46.0, 41.5],
        "anchors": {
            "J1": [5.5499, 12.99972, 90],
            "J3": [5.5499, 25.99944, 90],
            "J4": [16.34998, 5.84962, 0],
            "J5": [32.99968, 5.84962, 0],
            "J2": [49.45126, 18.00098, 270],
            "U2": [33.25114, 22.9489, 0],
            "U1": [15.99946, 15.19936, 0],
            "U3": [15.99946, 27.0002, 0],
            "SW1": [17.00022, 35.49904, 0],
            "LED1": [24.00046, 35.49904, 0],
            "Q1": [20.85086, 13.5001, 0],
        },
    },
    "PCB3": {
        "name": "CarePager-Mate", "width_mm": 60.0, "height_mm": 55.0,
        "rf_keepout": [33.0, 47.0, 51.0, 54.5],
        "anchors": {
            "J1": [4.89966, 14.00048, 270],
            "J2": [5.5499, 28.00096, 90],
            "J4": [5.5499, 41.00068, 90],
            "J3": [21.00072, 49.10074, 180],
            "J5": [42.99966, 5.84962, 0],
            "U2": [41.9989, 35.90036, 0],
            "SW1": [24.00046, 21.99894, 0],
            "BZ1": [42.99966, 18.49882, 0],
            "U1": [17.00022, 28.00096, 0],
            "U3": [18.00098, 39.99992, 0],
            "LED1": [18.00098, 11.99896, 0],
            "LED2": [21.99894, 11.99896, 0],
            "LED3": [25.99944, 11.99896, 0],
            "LED4": [29.99994, 11.99896, 0],
        },
    },
}


def board_layout(board_id: str) -> dict[str, Any]:
    if board_id not in BOARD_GEOMETRY:
        raise KeyError(board_id)
    spec = BOARD_GEOMETRY[board_id]
    return {"board": board_id, **spec, "safe_spacing_mil": 6.0, "edge_margin_mm": 0.8, "decoupling_max_mm": 3.5, "rf_keepout_policy": "NO_COMPONENTS|NO_WIRES|NO_POURS|NO_FILLS"}


def rf_keepout_records(board_id: str, pcb_uuid: str, last_ticket: int) -> bytes:
    """Appendable EasyEDA REGION records for the two copper faces, in mil.

    The layer 11 POLY is reserved for the finished board edge. Keepout
    constraints belong to REGION.prohibitType on each signal layer.
    """
    from hashlib import sha256

    x0, y0, x1, y1 = (round(v / 0.0254, 4) for v in BOARD_GEOMETRY[board_id]["rf_keepout"])
    path = [[x0, y0, "L", x0, y1, x1, y1, x1, y0, x0, y0]]
    rows = []
    for layer, side in ((1, "TOP"), (2, "BOTTOM")):
        name = f"RF_IPEX_KEEPOUT_{side}"
        uid = sha256(f"{pcb_uuid}:{name}".encode()).hexdigest()[:16]
        header = {"type": "REGION", "ticket": last_ticket + layer, "id": uid}
        body = {"partitionId": "", "groupId": 0, "locked": True,
                "layerId": layer, "width": 1, "regionType": "PROHIBIT",
                "prohibitType": ["COMPONENT", "VIA", "TRACK", "FILL", "COPPER"],
                "path": path, "name": "PROHIBIT"}
        rows.append("||".join(json.dumps(obj, separators=(",", ":")) for obj in (header, body)) + "|\n")
    return "".join(rows).encode("utf-8")


def write_layout_manifest(output: str | Path) -> Path:
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({key: board_layout(key) for key in BOARD_GEOMETRY}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    print(write_layout_manifest("artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/pcb-layout-manifest.json"))


def _path_box(path):
    """Single measured linear contour, allowing the native one-item wrapper."""
    from shapely.geometry import Polygon
    if isinstance(path,list) and len(path)==1 and isinstance(path[0],list):
        path=path[0]
    if not path or any(type(x) not in (int, float) and x not in ("L", "Z", "M") for x in path):
        raise ValueError("non-linear or multi-contour path: geometric audit required")
    xy = [x for x in path if type(x) in (int, float)]
    if len(xy) < 6 or len(xy) % 2:
        raise ValueError("invalid outline")
    geom = Polygon(list(zip(xy[::2], xy[1::2])))
    if not geom.is_valid or geom.is_empty or geom.area <= 0:
        raise ValueError("malformed polygon")
    return geom


def mounting_cuts(records, width, height):
    """Count only the verified circular multilayer slot form, never graphics.

    A shape test is not proof of an NPTH drill file or a fit measurement.
    """
    expected = {(x,y) for x in (3,width-3) for y in (3,height-3)}
    found = []
    for header, item in records:
        if header["type"] != "FILL" or item.get("layerId") != 12:
            continue
        p = item.get("path") or []
        if (item.get("netName") != "" or item.get("fillStyle") != "SOLID"
                or item.get("isBridgingCopper") or item.get("networkList")
                or len(p) != 1 or not isinstance(p[0], list)
                or len(p[0]) != 4 or p[0][0] != "CIRCLE"):
            raise ValueError("unverified multilayer cut")
        x, y, r = (v*.0254 for v in p[0][1:])
        hit = [q for q in expected if max(abs(x-q[0]),abs(y-q[1])) < .001]
        if len(hit) != 1 or abs(2*r-3.2) >= .001:
            raise ValueError("unexpected, duplicate, or off-centre cut")
        expected.remove(hit[0])
        found.append({"id":header["id"], "center_mm":[round(x,6),round(y,6)],"diameter_mm":round(2*r,6)})
    return found


def _boxes(part, pose=None):
    from shapely.geometry import box
    from shapely.affinity import translate, rotate
    x, y, angle = pose or (part["x"], part["y"], part["rotation"])
    def world(x0, y0, w, h):
        return translate(rotate(box(x0, y0, x0+w, y0+h), angle, (0, 0)), x, y)
    return [world(p["x"] - p["w"]/2, p["y"] - p["h"]/2, p["w"], p["h"]) for p in part["pads"]]


def _envelope(boxes):
    from shapely.ops import unary_union
    return unary_union(boxes).envelope


def _pairs(polygons):
    from itertools import combinations
    return [f"{a}/{b}" for a, b in combinations(sorted(polygons), 2)
            if polygons[a].intersection(polygons[b]).area > 0.0001]


def propose_legends(outline, boxes, vias):
    """Four 15 mil stand-off candidates. Reject ambiguous or occupied positions.

    This is a planning aid, not proof that a font rendered in a client.
    Use a conservative full-height square glyph with 6 mil stroke allowance.
    """
    from shapely.geometry import box, Point
    from shapely.strtree import STRtree
    height, gap, stroke = (n * 0.0254 for n in (35, 15, 6))
    obstacles = [pad for group in boxes.values() for pad in group]
    obstacles.extend(Point(*via["center"]).buffer(via["diameter"]/2) for via in vias)
    tree = STRtree(obstacles)
    reserved, result = [], {}
    for ref in sorted(boxes, key=lambda x: (-len(x), x)):
        x0, y0, x1, y1 = _envelope(boxes[ref]).bounds
        x, y, w = (x0+x1)/2, (y0+y1)/2, height*len(ref)
        for cx, cy in [(x, y1+gap+height/2), (x, y0-gap-height/2), (x0-gap-w/2, y), (x1+gap+w/2, y)]:
            footprint = box(cx-w/2, cy-height/2, cx+w/2, cy+height/2).buffer(stroke/2)
            if (outline.contains(footprint) and len(tree.query(footprint, predicate="intersects")) == 0
                    and not any(t.intersects(footprint) for t in reserved)):
                reserved.append(footprint)
                result[ref] = [round(cx, 4), round(cy, 4)]
                break
    return {"planned_centers_mm": result, "unplaced": sorted(boxes.keys() - result.keys()),
            "font_height_mil": 35, "stroke_mil": 6, "applied_to_pcb": False}


def audit_layout(path: Path, board_id: str) -> dict:
    """Measure existing pad envelopes, not the target drawing or cached manifest."""
    from shapely.geometry import box, Point, LineString
    from shapely.ops import unary_union
    from wish2care.pcb_projection import project_pcb
    from tools.eda_boundary.native_records import effective_records

    spec, actual = board_layout(board_id), project_pcb(path)
    outline, = [_path_box(points) for points in actual["outlines"]]
    bounds = [round(v, 3) for v in outline.bounds]
    intended = [0, 0, spec["width_mm"], spec["height_mm"]]
    target_rf = box(*spec["rf_keepout"])
    declared = [_path_box(path) for path in actual["declared_rf"]]
    parts = {c["ref"]: c for c in actual["components"]}
    pads = {name: _boxes(item) for name, item in parts.items()}
    hull = {name: _envelope(bs) for name, bs in pads.items()}
    target = {ref: _envelope(_boxes(parts[ref], pose)) for ref, pose in spec["anchors"].items() if ref in parts}
    delta = {}
    for ref, pose in spec["anchors"].items():
        if ref not in parts:
            delta[ref] = None
            continue
        item = parts[ref]
        current = [item["x"], item["y"], item["rotation"]]
        if any(abs(a-b) > .0254 for a, b in zip(current, pose)):
            delta[ref] = current
    # Include all 39 module pads. The IPEX cable exits above the module.
    module, = (ref for ref, item in parts.items() if item["lcsc"] == "C328062")
    rf_intrusion = [ref for ref, poly in hull.items() if target_rf.intersects(poly)]
    for index, line in enumerate(actual["lines"]):
        if LineString([line["a"], line["b"]]).distance(target_rf) <= line["width"] / 2:
            rf_intrusion.append(f"line:{index}")
    for index, via in enumerate(actual["vias"]):
        if Point(*via["center"]).distance(target_rf) <= via["diameter"] / 2:
            rf_intrusion.append(f"via:{index}")
    for index, fill in enumerate(actual["fills"]):
        if fill["layer"] in (1, 2) and _path_box(fill["path"]).intersects(target_rf):
            rf_intrusion.append(f"{fill['kind']}:{index}")
    over = [ref for ref, poly in hull.items() if not outline.buffer(-.8).covers(poly)]
    overlap = _pairs(hull)
    pad_intersections = [s for s in overlap if any(a.intersection(b).area > 0.0001
                         for a in pads[s.split("/")[0]] for b in pads[s.split("/")[1]])]
    decoupling = {}
    # Report the distance to actual supply pads. On the Hub C1..3 are explicitly paired with U2.
    for ref, c in parts.items():
        if not ref.startswith("C"):
            continue
        matches = []
        for cap, g in zip(c["pads"], pads[ref]):
            if cap["net"] not in {"3V3", "VBUS", "VBAT", "VSYS", "VBUS_PROT"}:
                continue
            for name, ic in parts.items():
                if not name.startswith("U") or (board_id == "PCB1" and ref in {"C1","C2","C3"} and name != "U2"):
                    continue
                for pad, other in zip(ic["pads"], pads[name]):
                    if pad["net"] == cap["net"]:
                        matches.append((round(g.distance(other), 4), name+"."+pad["n"]))
        if matches:
            distance, receiver = min(matches)
            decoupling[ref] = {"closest_supply_pad": receiver, "gap_mm": distance}
    zones = {}
    for layer in (1, 2):
        regions = [_path_box(x["path"]) for x in actual["fills"] if x["net"] == "GND" and x["layer"] == layer]
        merged = unary_union(regions)
        zones[layer] = {"declared_regions": len(regions), "area_mm2": round(merged.area, 5),
                        "bounds_mm": [round(v, 5) for v in merged.bounds] if not merged.is_empty else [],
                        "intersects_target_rf": merged.intersects(target_rf),
                        "covers_board_span": not merged.is_empty and merged.envelope.area >= outline.area*.5}
    records = effective_records(path, "PCB")
    holes = mounting_cuts(records, spec["width_mm"], spec["height_mm"])
    ids = {h.get("id") for h,v in records if h["type"] in {"FILL", "POUR", "POLY", "REGION"}}
    locators = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if any(k in line for k in ('"POLY"', '"FILL"', '"POUR"', '"REGION"')):
            head, _, _ = line.partition("||")
            item = json.loads(head)
            if item.get("id") in ids:
                locators[item["id"]] = number
    clearance = actual["min_spacing_mil"]
    rf_match = (sorted(actual["rf_layers"]) == [1, 2] and len(declared) == 2
                and all(shape.equals(target_rf) for shape in declared)
                and outline.contains(target_rf) and len(pads[module]) == 39)
    counts = {"segments": len(actual["lines"]), "vias": len(actual["vias"]), "pads": sum(map(len, pads.values()))}
    flags = {"spacing_at_least_5p9_mil": clearance is not None and clearance >= 5.9,
             "outline": bounds == intended and outline.is_valid,
             "holes_present": len(holes) == 4, "rf_matches": rf_match,
             "active_6mil": actual["active_spacing_mil"] is not None and actual["active_spacing_mil"] >= 6, "anchors_match": not delta,
             "gnd_span_screen": all(z["covers_board_span"] and not z["intersects_target_rf"] for z in zones.values()),
             "no_package_envelope_overlaps": not overlap, "no_non_rf_intrusions": not rf_intrusion,
             "edge_margin": not over,
             "local_caps": bool(decoupling) and all(d["gap_mm"] <= 3.5 for d in decoupling.values())}
    return {"offline_screen_ok": all(flags.values()), "checks": flags, "native_drc": None, "counts": counts,
            "actual_outline_mm": bounds, "intended_outline_mm": intended, "min_spacing_mil": clearance,
            "rf_layers": actual["rf_layers"], "rf_intrusion": rf_intrusion,
            "module_pad_envelope_gap_mm": round(hull[module].distance(target_rf), 4),
            "rf_target_mm": spec["rf_keepout"], "rf_record_mm": [list(p.bounds) for p in declared],
            "gnd": zones, "mounting_cuts": holes, "declared_zones_only": True,
            "active_spacing_mil": actual["active_spacing_mil"], "source_lines": locators, "pad_envelope_overlap_candidates": overlap,
            "pad_rectangle_intersections": pad_intersections, "rf_envelope_candidates": rf_intrusion,
            "too_close_to_edge": over, "anchor_deviations": delta, "target_anchor_envelope_overlaps": _pairs(target),
            "supply_pad_proximity": decoupling, "silk_draft": propose_legends(outline, pads, actual["vias"])}
