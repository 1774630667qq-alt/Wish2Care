"""Reconstruct pin connectivity from actual drawing geometry, not generator claims."""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
from functools import lru_cache

from .native_records import effective_records, stream


def _symbols(path: Path):
    shapes = defaultdict(dict)
    numbers = defaultdict(dict)
    active = None
    for h, p in stream(path):
        if h["type"] == "DOCHEAD":
            active = p["uuid"] if p and p["docType"] == "SYMBOL" else None
        elif active and h["type"] == "PIN":
            if p is None:
                shapes[active].pop(h["id"], None)
            else:
                shapes[active][h["id"]] = p
        elif active and p and h["type"] == "ATTR" and p.get("key") == "Pin Number":
            numbers[active][p["parentId"]] = str(p["value"])
    return shapes, numbers


@lru_cache(maxsize=1)
def _anode_branches():
    """Only same-page 330 ohm / LED anodes can omit a port in this design."""
    from eda_adapter.sch_multipage import PAGE_ALLOCATION
    from wish2care.catalog import CATALOG
    from wish2care.families.care_mesh_pro import build_care_mesh_pro

    result = {}
    for board in build_care_mesh_pro().boards:
        parts = {c.ref: c.catalog_id for c in board.components}
        for n in board.nets:
            if not n.name.endswith("_ANODE"):
                continue
            pins = {pin.split(".")[0]: pin.split(".")[1] for pin in n.pins}
            r, = [ref for ref, pin in pins.items() if parts[ref] == "res_330_basic" and pin == "2"]
            led, = [ref for ref, pin in pins.items() if parts[ref].startswith("led_") and pin == "1"]
            page, = [name for name, refs in PAGE_ALLOCATION[board.name] if r in refs and led in refs]
            if len(n.pins) != 2:
                raise ValueError("unexpected anode tap")
            result[page, n.name] = {ref + "." + pin: CATALOG[parts[ref]]["lcsc_id"]
                                    for ref, pin in pins.items()}
    return result


def direct_anode(page, name, contacts, graph, nodes):
    """Require an unbranched physical path terminating at the two proper pins."""
    expected = _anode_branches().get((page, name))
    if not expected or len(contacts) != 2:
        return False
    tips = {pt for pt in nodes if len(graph[pt]) == 1}
    return (all(len(graph[pt]) in (1, 2) for pt in nodes) and len(tips) == 2
            and tips == {pt for pt, _, _ in contacts}
            and expected == {role: sku for _, role, sku in contacts})


def _layout(path, rows, direct):
    """Measure actual text and conductor envelopes independently of placement order."""
    from eda_adapter.schematic_labels import _field_index, _symbols as symbol_boxes, _text_width
    from eda_adapter.r6_sheet_geometry import ZONES
    from .schematic_certificate import conductor_map

    def need(test, why):
        if not test:
            raise ValueError(why)

    def overlap(a, b, gap=0):
        return (a[0] < b[2] + gap and b[0] < a[2] + gap
                and a[1] < b[3] + gap and b[1] < a[3] + gap)

    boxes = [(p["dotX1"], p["dotY1"], p["dotX2"], p["dotY2"]) for h, p in rows if h["type"] == "RECT"]
    spec = ZONES[path.stem]
    need(len(boxes) == len(spec) and len(set(boxes)) == len(boxes), "wrong partition count")
    for i, (l, b, r, t) in enumerate(boxes):
        need(65 <= l < r <= 1105 and 225 <= b < t <= 770, "partition outside drawing area")
        need(not any(overlap(boxes[i], other, 10) for other in boxes[:i]), "partition spacing")

    def zone(rect, key):
        l, b, r, t = rect
        hits = [i for i, (x, y, u, v) in enumerate(boxes) if x+6 <= l <= r <= u-6 and y+6 <= b <= t <= v-6]
        need(len(hits) == 1, f"boundary intrusion: {key}")
        return hits[0]

    fields, _, attributes = _field_index(rows)
    objects = {h["id"]: v for h, v in rows if h["type"] == "COMPONENT"}
    symbols = symbol_boxes(path, objects, fields)
    occupied, location, titles, notes, components = [], {}, {}, {}, defaultdict(set)
    for uid, box in symbols.items():
        location[uid] = zone(box, uid)
        ref = fields[uid].get("Designator")
        if ref:
            components[location[uid]].add(ref)
        # Library extents already include a 2.5 unit margin on all four sides.
        need(not any(overlap(box, other, -5) for other, _ in occupied), f"symbol overlap: {uid}")
        occupied.append((box, uid))

    wires = set()
    for h, v in rows:
        if h["type"] != "LINE":
            continue
        x, y, u, w = (v[k] for k in ("startX", "startY", "endX", "endY"))
        rect = min(x,u)-1.6, min(y,w)-1.6, max(x,u)+1.6, max(y,w)+1.6
        wire = v["lineGroup"]
        index = zone(rect, h["id"])
        need(location.setdefault(wire, index) == index, "cross-partition wire")
        occupied.append((rect, h["id"]))
        wires.add(wire)
    _, groups, _, _ = conductor_map(rows)
    need(len(wires) == len(groups), "multiple automatic labels on a conductor")

    def place(box, key):
        conflict = next((uid for rect, uid in occupied if overlap(rect, box)), None)
        need(conflict is None, f"text collision: {key} and {conflict}")
        occupied.append((box, key))
        return zone(box, key)

    for h, v in rows:
        if h["type"] != "TEXT":
            continue
        x, y, size = v["x"], v["y"], v["fontSize"]
        need(v["rotation"] == 0 and v["align"] == "LEFT_TOP" and size in (9, 13), "invalid caption")
        z = place((x-3, y-size-3, x+_text_width(v["value"], size)+3, y+2), h["id"])
        dest = titles if size == 13 else notes
        need(z not in dest, "repeated caption")
        dest[z] = v["value"]
    for _, title, note, owners in spec:
        ids = {ref for text, _, _ in owners for ref in text.split()}
        need(any(group == ids and titles.get(i) == title and notes.get(i) == note
                 for i, group in components.items()), f"incorrect functional partition: {title}")

    shown, labels = Counter(), set()
    for key, v in attributes.items():
        name, owner = v["key"], v["parentId"]
        need(not v.get("keyVisible"), "unexpected attribute key")
        if not v.get("valueVisible"):
            need(name != "NET", "implicit automatic NET label")
            continue
        need(v["rotation"] == 0 and v["align"] == "CENTER_MIDDLE", "rotated or implicit label")
        size, text, x, y = v["fontSize"], v["value"], v["x"], v["y"]
        need(size in (7, 8) and text and v["fontFamily"] == "Arial", "unsupported label metric")
        if text.startswith("={") and text.endswith("}"):
            text = fields[owner][text[2:-1]]
        w, h = _text_width(text, size)/2+1.5, size*.70+1.5
        need(place((x-w, y-h, x+w, y+h), key) == location[owner], "label in wrong partition")
        if name == "NET":
            labels.add(owner)
        else:
            shown[owner] += 1
    need(labels == wires and shown == Counter({uid: 2 for uid in symbols if "Designator" in fields[uid]}),
         "missing component or net label")
    need(sorted(direct) == sorted(n for page, n in _anode_branches() if page == path.stem),
         "missing direct LED path or redundant LED port")

    table, = [v for h, v in stream(path) if h["type"] == "TABLE" and v]
    cell, = [c for c in table["tableCell"] if c["value"] == "={@Page Name}"]
    style = cell["fontStyle"]
    size = style["fontSize"]
    # Native SimSun ASCII uses a half-em advance, independent of the locale.
    need(style["fontFamily"] == "宋体" and style["vAlign"] == "MIDDLE" and 10 <= size <= 12
         and size + 6 <= table["rowSizes"][cell["rowIndex"]]
         and size*len(path.stem)/2 + 10 <= table["colSizes"][cell["columnIndex"]], "page title clipped")
    return {"partitions": len(boxes), "horizontal_nets": len(labels), "title_size": size,
            "component_labels": sum(shown.values())}


def scan_page(path: Path, *, require_r6=False) -> dict:
    rows = effective_records(path, "SCH_PAGE")
    shapes, numbers = _symbols(path)
    attrs, nets, graph, marks = (defaultdict(dict), defaultdict(set), defaultdict(set), defaultdict(set))
    refs = {}
    errors, pins, nc = [], [], set()
    seen_points = []
    lines = 0
    for h, p in rows:
        if h["type"] == "ATTR":
            attrs[p["parentId"]][p["key"]] = p.get("value")
    for h, p in rows:
        key = h.get("id")
        if h["type"] == "COMPONENT":
            fields = attrs[key]
            if "Company" in fields:
                continue
            anchor = p["x"], p["y"]
            seen_points.append(anchor)
            if "Designator" not in fields:
                name = fields.get("Global Net Name") or fields.get("Name")
                if name:
                    marks[anchor].add(name)
                    if fields.get("Global Net Name") and (p["rotation"] or p["isMirror"]):
                        errors.append(f"inverted power flag {name}")
                else:
                    errors.append(f"unidentified marker {key}")
                continue
            ref = fields["Designator"]
            if ref in refs:
                errors.append(f"repeated designator {ref}")
            refs[ref] = fields.get("Supplier Part")
            symbol = fields.get("Symbol")
            if not shapes.get(symbol):
                errors.append(f"{ref}: missing pin definition")
            for pin, row in shapes[symbol].items():
                if row.get("partId") != p["partId"]:
                    continue
                number = numbers[symbol][pin]
                dx, dy = row["x"], row["y"]
                for _ in range(int(p.get("rotation", 0)) // 90):
                    dx, dy = -dy, dx
                if p.get("isMirror"):
                    dx = -dx
                pos = (anchor[0] + dx, anchor[1] + dy)
                mode = attrs[key + "-" + pin].get("NO_CONNECT")
                if mode not in ("yes", "no"):
                    errors.append(f"{ref}.{number}: no explicit NC status")
                role = f"{ref}.{number}"
                if mode == "yes":
                    nc.add(role)
                pins.append((pos, role, mode))
                seen_points.append(pos)
        elif h["type"] == "LINE" and p.get("lineGroup"):
            lines += 1
            a = (p["startX"], p["startY"])
            b = (p["endX"], p["endY"])
            seen_points.extend([a, b])
            if a == b or (a[0] != b[0] and a[1] != b[1]):
                errors.append(f"invalid Manhattan segment: {a}/{b}")
                continue
            # The authoring source uses 5-unit pitch. Follow the copper-like
            # paths, including T junctions and potential accidental crossings.
            dx = (b[0] > a[0]) - (b[0] < a[0])
            dy = (b[1] > a[1]) - (b[1] < a[1])
            if not all(isinstance(v, (int, float)) and v % 5 == 0 and -1500 <= v <= 1500 for v in (*a, *b)):
                errors.append(f"off-grid route: {a}/{b}")
                continue
            label = attrs[p["lineGroup"]].get("NET")
            while a != b:
                nxt = a[0] + 5 * dx, a[1] + 5 * dy
                graph[a].add(nxt)
                graph[nxt].add(a)
                if label:
                    nets[nxt].add(label)
                a = nxt
    labels = {}
    standalone = []
    clusters = {}
    for first in graph:
        if first in labels:
            continue
        pending, visited = [first], set()
        while pending:
            pos = pending.pop()
            if pos not in visited:
                visited.add(pos)
                pending.extend(graph[pos] - visited)
        named = {net for pos in visited for net in marks.get(pos, set())}
        claimed = {net for pos in visited for net in nets.get(pos, set())}
        if not named and len(claimed) == 1:
            net, = claimed
            contacts = [(pt, role, refs[role.split(".")[0]]) for pt, role, mode in pins
                        if pt in visited and mode == "no"]
            if direct_anode(path.stem, net, contacts, graph, visited):
                standalone.append(net)
                named = {net}
        if len(named) != 1 or claimed != named:
            errors.append(f"open/short/naming mismatch at {first}: ports={sorted(named)} labels={sorted(claimed)}")
        for pos in visited:
            labels[pos] = next(iter(named), None)
            clusters[pos] = first
    stranded = set(marks) - graph.keys()
    if stranded:
        errors.append(f"detached markers: {len(stranded)}")
    endpoints, local_groups = {}, defaultdict(set)
    for pos, role, mode in pins:
        if mode == "yes":
            if pos in graph:
                errors.append(f"NC connected: {role}")
            continue
        if not labels.get(pos):
            errors.append(f"unwired pin: {role}")
            continue
        if endpoints.get(role, labels[pos]) != labels[pos]:
            errors.append(f"duplicate pad conflict: {role}")
        endpoints[role] = labels[pos]
        local_groups[clusters[pos]].add(role)
    if any(not (65 <= x <= 1105 and 65 <= y <= 770) or (x >= 445 and y <= 205) for x, y in seen_points):
        errors.append("sheet bounds or title intrusion")
    if "Label Repair" in path.read_text(encoding="utf-8"):
        errors.append("dirty title block")
    linked = [sorted(v) for v in local_groups.values() if len({x.split(".")[0] for x in v}) > 1]
    if not linked:
        errors.append("no direct inter-component links")
    layout = {}
    if require_r6:
        try:
            layout = _layout(path, rows, standalone)
        except (KeyError, ValueError, TypeError, IndexError) as exc:
            errors.append(f"invalid R6 layout: {exc}")
    return {"page": path.stem, "refs": refs, "errors": errors, "endpoints": endpoints, "layout": layout,
            "direct_anodes": sorted(standalone), "nc": sorted(nc), "lines": lines, "local_links": linked}


def audit_schematics(root: Path, *, require_r6=False) -> dict:
    from eda_adapter.sch_multipage import PAGE_ALLOCATION
    from wish2care.families.care_mesh_pro import build_care_mesh_pro
    from wish2care.catalog import CATALOG

    boards = {}
    for i, board in enumerate(build_care_mesh_pro().boards, 1):
        folder = root / "sch" / f"Schematic{i}"
        expected = {endpoint: net.name for net in board.nets for endpoint in net.pins}
        catalog = {part.ref: CATALOG[part.catalog_id]["lcsc_id"] for part in board.components}
        pages, errors, endpoints = [], [], {}
        counter = Counter()
        for name, refs in PAGE_ALLOCATION[board.name]:
            path = folder / f"{name}.esch2"
            try:
                report = scan_page(path, require_r6=require_r6)
                if set(report["refs"]) != set(refs) or len(refs) < 8:
                    errors.append(f"{name}: unexpected components")
                if any(catalog.get(ref) != code for ref, code in report["refs"].items()):
                    errors.append(f"{name}: native part identity differs from IR")
                counter.update(report["refs"].keys())
                endpoints.update(report["endpoints"])
                errors.extend(f"{name}: {e}" for e in report["errors"])
                pages.append(report)
            except (KeyError, ValueError, OSError, TypeError) as exc:
                errors.append(f"{name}: {exc}")
        if counter != Counter(catalog.keys()):
            errors.append("duplicate or missing references")
        if endpoints != expected:
            errors.append("netlist differences: " + ", ".join(sorted(
                k for k in set(endpoints) | set(expected) if endpoints.get(k) != expected.get(k))))
        boards[board.name] = {"ok": not errors, "components": len(counter), "logical_endpoints": len(endpoints),
                              "errors": errors, "pages": pages}
    return {"schema": "wish2care.sheet-geometry/v2", "boards": boards,
            "ok": all(r["ok"] for r in boards.values()), "native_drc": "not measured"}
