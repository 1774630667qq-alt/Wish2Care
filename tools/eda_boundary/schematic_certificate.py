"""Read-only equivalence proof for the nine measured 4.1.126 schematic pages.

Do not treat agreeing net text as connectivity. Reconstruct copper-like drawing
edges on the actual 5-unit grid, including T-junctions, and place the transformed
library pins, NC declarations, flags and ports on that graph. Reconcile it with
the family, the active PCB pad mappings and the project sheet index.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from wish2care.audit.epcb_parser import parse_epcb2
from wish2care.pcb_projection import project_pcb
from .native_records import effective_records, stream
from .verify_schematic_geometry import audit_schematics, _symbols, direct_anode


def _require(test, note):
    if not test:
        raise ValueError(note)


def _hash(x):
    return sha256(json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()).hexdigest()


def _symbol_titles(path):
    uid, titles = None, {}
    for h, v in stream(path):
        if h["type"] == "DOCHEAD":
            uid = v["uuid"] if v["docType"] == "SYMBOL" else None
        if uid and h["type"] == "META" and v:
            titles[uid] = v["title"]
    return titles


def grid(a, b):
    x, y = a
    X, Y = b
    _require(all(type(v) in (int, float) and v % 5 == 0 and abs(v) < 2000 for v in (*a, *b))
             and ((x == X) != (y == Y)), "invalid Manhattan segment")
    dx, dy = (X > x) - (X < x), (Y > y) - (Y < y)
    for step in range(0, int(max(abs(X-x), abs(Y-y))) + 1, 5):
        yield (x + step*dx, y + step*dy)


def conductor_map(rows):
    """Associate each WIRE/NET with one physically connected island."""
    keys = [h["id"] for h, _ in rows if h["type"] == "WIRE"]
    wire_ids = set(keys)
    _require(len(keys) == len(wire_ids), "duplicate wire")
    adjacency, trace = defaultdict(set), defaultdict(list)
    labels = {}
    for h, v in rows:
        if h["type"] == "ATTR" and v["key"] == "NET":
            parent = v["parentId"]
            _require(parent in wire_ids and parent not in labels and v.get("value"),
                     f"orphan or duplicate NET on {parent}")
            labels[parent] = (h["id"], v["value"])
        if h["type"] == "LINE" and v.get("lineGroup"):
            wid = v["lineGroup"]
            _require(wid in wire_ids, f"unknown WIRE {wid}")
            pts = list(grid((v["startX"], v["startY"]), (v["endX"], v["endY"])))
            trace[wid].extend(pts)
            for a, b in zip(pts, pts[1:]):
                adjacency[a].add(b)
                adjacency[b].add(a)
    _require(set(trace) == wire_ids and wire_ids, "empty or unowned WIRE")
    _require(set(labels) == wire_ids and len({v[0] for v in labels.values()}) == len(labels),
             "missing or reused NET attribute")
    roots = {}
    for node in sorted(adjacency):
        if node in roots:
            continue
        stack = [node]
        while stack:
            q = stack.pop()
            if q in roots:
                continue
            roots[q] = node
            stack.extend(adjacency[q])
    groups = defaultdict(list)
    for key, pts in trace.items():
        island, = {roots[p] for p in pts}
        groups[island].append(key)
    for island, members in groups.items():
        names = {labels[k][1] for k in members if k in labels}
        _require(len(names) == 1, f"{island}: short or unlabelled island")
    return roots, groups, labels, adjacency


def _local_directions(path, rows, fields, names, sheet):
    """Recover R6 project-local IN/OUT provenance from symbol and device records."""
    from eda_adapter.native_schematic import _native_docs
    from eda_adapter.schematic_signal_ports import _guid
    from .port_geometry import study_symbol

    docs = _native_docs(path)
    checked, targets = {}, {}
    for h, v in rows:
        if h["type"] != "COMPONENT":
            continue
        uid = h["id"]
        f = fields[uid]
        name = names[f["Symbol"]]
        if name not in ("Netport-IN", "Netport-OUT"):
            continue
        direction = name.removeprefix("Netport-")
        symbol, part, device = (_guid(sheet, typ, direction) for typ in ("SYMBOL", "PART", "DEVICE"))
        if symbol not in checked:
            checked[symbol] = study_symbol(docs["SYMBOL", symbol].values(), direction, own=True)
            meta = docs["DEVICE", device]["META", "META"][1]
            _require(meta["title"] == name and meta["attributes"]["Symbol"] == symbol
                     and checked[symbol]["part"] == part, "incorrect project-local terminal")
        targets[uid] = dict(kind=direction, angle=v["rotation"], net=f["Name"], symbol=symbol,
                            device=device, part=part, sheet=sheet)
    return targets


def page_certificate(path: Path, *, verified_ports=None):
    targets, accepted = verified_ports or {}, set()
    rows = effective_records(path, "SCH_PAGE")
    header, = [v for h, v in rows if h["type"] == "DOCHEAD"]
    meta, = [v for h, v in rows if h["type"] == "META"]
    fields, devices, ports, pins = defaultdict(dict), {}, {}, {}
    sym, numbers = _symbols(path)
    names = _symbol_titles(path)
    roots, groups, labels, adjacency = conductor_map(rows)
    for h, v in rows:
        if h["type"] == "ATTR":
            attrs = fields[v["parentId"]]
            _require(v["key"] not in attrs, f"duplicate attribute: {v['key']}")
            attrs[v["key"]] = v.get("value")
    if verified_ports is None and sum(h["type"] == "RECT" for h, v in rows) > 1:
        targets = _local_directions(path, rows, fields, names, header["uuid"])
    frame_count = 0
    for h, v in rows:
        if h["type"] != "COMPONENT":
            continue
        uid, pos = h["id"], (v["x"], v["y"])
        f = fields[uid]
        if "Company" in f:
            frame_count += 1
            continue
        angle = v["rotation"]
        _require(not v.get("isMirror") and angle in (0, 90, 180, 270), "unsupported pose")
        symbol = f["Symbol"]
        if "Designator" not in f:
            kind = names[symbol]
            net, alias = f.get("Name"), f.get("Global Net Name")
            selected = targets.get(uid)
            if selected is None:
                _require(kind in ("Ground-GND", "Power-5V", "Netport-BI"), f"invalid marker {uid}")
                if kind == "Netport-BI":
                    direction = "BI"
                    _require(not alias, f"port unexpectedly carries global alias: {uid}")
                else:
                    direction = "FLAG"
                    _require(angle == 0 and net == alias and ((net == "GND") == (kind == "Ground-GND")),
                             f"power/ground type or alias: {uid}")
            else:
                direction = selected["kind"]
                _require(direction in ("IN","OUT") and kind=="Netport-"+direction
                         and selected["angle"]==angle and not alias and selected["net"]==net
                         and selected["symbol"]==symbol and selected["device"]==f["Device"]
                         and selected["part"]==v["partId"] and selected["sheet"]==header["uuid"],
                         f"unverified directional terminal: {uid}")
                accepted.add(uid)
            _require(pos in roots and net, f"detached marker: {uid}")
            ports[uid] = {"net": net, "alias": alias, "symbol": symbol, "type": kind, "angle": angle,
                          "board_global": bool(alias), "direction": direction,
                          "xy": pos, "node": roots[pos]}
            continue
        ref = f["Designator"]
        _require(ref and ref not in devices, f"duplicate ref: {ref}")
        devices[ref] = {"component": uid, "unique": f["Unique ID"], "symbol": symbol,
                        "device": f["Device"], "supplier": f["Supplier Part"], "part": v["partId"],
                        "xy": pos, "angle": angle}
        for ident, pin in sym[symbol].items():
            if pin["partId"] != v["partId"]:
                continue
            dx, dy = pin["x"], pin["y"]
            for _ in range(angle // 90):
                dx, dy = -dy, dx
            p = (pos[0] + dx, pos[1] + dy)
            role = ref + "." + numbers[symbol][ident]
            mode = fields[uid + "-" + ident].get("NO_CONNECT")
            _require(mode in ("yes", "no") and (mode == "no") == (p in roots), f"{role}: NC mismatch")
            physical = role + ":" + ident
            _require(physical not in pins, f"duplicate physical pin: {physical}")
            pins[physical] = {"xy": p, "id": ident, "role": role, "nc": mode == "yes", "node": roots.get(p)}
    _require(frame_count == 1, "drawing frame count")
    _require(accepted == set(targets), "missing approved port")
    regions, anchors = [], []
    for root, wires in sorted(groups.items()):
        net, = {labels[k][1] for k in wires if k in labels}
        markers = sorted(uid for uid, x in ports.items() if x["node"] == root)
        roles = sorted(k for k, v in pins.items() if v["node"] == root)
        if not markers:
            contacts = [(pins[k]["xy"], pins[k]["role"], devices[pins[k]["role"].split(".")[0]]["supplier"])
                        for k in roles]
            nodes = {pt for pt in roots if roots[pt] == root}
            _require(direct_anode(path.stem, net, contacts, adjacency, nodes),
                     f"unverified portless wire: {net}")
        _require(roles and all(ports[k]["net"] == net for k in markers),
                 f"{path.stem}: marker / wire / pin mismatch at {root}: {net}")
        regions.append({"node": root, "net": net, "contacts": roles, "markers": markers,
                        "wire_ids": sorted(wires)})
        anchors.extend((pins[k]["role"], net) for k in roles)
    identities = defaultdict(list)
    for pin in pins.values():
        identities[pin["role"]].append(pin)
    for key, group in identities.items():
        if len(group) > 1:
            # USB-C shell: four physical tabs, exactly one logical ground.
            _require(key == "J1.0" and len(group) == 4 and len({q["node"] for q in group}) == 1
                     and [n for role, n in anchors if role == key] == ["GND"] * 4,
                     f"unproved alias set {key}")
    edges = sorted((a, b) for a, neighbours in adjacency.items() for b in neighbours if a < b)
    _require(len(anchors) == sum(not q["nc"] for q in pins.values()), "stranded pin")
    return {"uuid": header["uuid"], "sch": meta["schematic"], "devices": devices, "pins": pins,
            "ports": ports, "nets": dict(anchors), "regions": regions, "edges_sha256": _hash(edges),
            "wire_labels": len(labels), "segments5": len(edges)}


def certificate(stage: Path, *, verified_ports=None):
    allowed = verified_ports or {}
    matched = set()
    report = audit_schematics(stage)
    _require(report["ok"], "independent IR, page and pin audit failed")
    descriptor, = stage.glob("*.eprj3")
    profile = json.loads(descriptor.read_bytes())["profile"]
    result = {"boards": {}, "labels": {}, "totals": defaultdict(int)}
    counted = set()
    for i, (board, rules) in enumerate(report["boards"].items(), 1):
        path = stage / "pcb" / f"PCB{i}.epcb2"
        pcb = parse_epcb2(path)
        physical = project_pcb(path)["components"]
        pad_keys = [(c["ref"] + "." + p["n"], p["net"] or "") for c in physical for p in c["pads"]]
        pad_ids = {p["native_id"] for c in physical for p in c["pads"]}
        _require(len(pad_ids) == len(pad_keys), "nonunique native pad identity")
        _require(not pcb["errors"], "PCB parse failed")
        components = {c["ref"]: c for c in pcb["components"]}
        _require(len(components) == len(pcb["components"]), "ambiguous PCB ref")
        pcb_nets = {v["ref"] + "." + k: n for v in components.values()
                    for k, n in v["pin_nets"].items() if n}
        pages, devices, endpoints, identifiers, bus = {}, {}, {}, set(), defaultdict(list)
        for raw in rules["pages"]:
            name = raw["page"]
            p = stage / f"sch/Schematic{i}" / (name + ".esch2")
            sheet = page_certificate(p, verified_ports=allowed.get(name))
            if name in allowed:
                matched.add(name)
            sheet_id = sheet["uuid"]
            entry = profile["sheets"][sheet_id]
            sch = profile["schematics"][sheet["sch"]]
            _require(sheet_id not in counted and entry["title"] == name and
                     entry["schematic_uuid"] == sheet["sch"] and
                     profile["boards"][sch["board"]]["title"] == board, "wrong sheet owner")
            counted.add(sheet_id)
            _require(raw["endpoints"] == sheet["nets"], "independent endpoint disagreement")
            for ref, obj in sheet["devices"].items():
                _require(ref not in devices and obj["component"] not in identifiers,
                         f"duplicate device: {ref}")
                _require(obj["supplier"] == components[ref]["lcsc_id"], f"PCB material: {ref}")
                devices[ref] = obj
                identifiers.add(obj["component"])
            _require(not (set(sheet["nets"]) & set(endpoints)), "repeated endpoint")
            endpoints.update(sheet["nets"])
            for ident, port in sheet["ports"].items():
                bus[port["net"]].append([sheet_id, ident, port["direction"], port["alias"], port["angle"]])
            result["labels"][name] = sheet.pop("wire_labels")
            for k in ("devices", "regions", "pins", "ports", "nets", "segments5"):
                result["totals"][k] += sheet[k] if k == "segments5" else len(sheet[k])
            pages[name] = sheet
        _require(set(devices) == set(components) and pcb_nets == endpoints, f"{board}: PCB-net parity")
        sch_pins = [(p["role"], sheet["nets"].get(p["role"], "")) for sheet in pages.values()
                    for p in sheet["pins"].values()]
        diff = Counter(pad_keys) - Counter(sch_pins)
        absent = Counter(sch_pins) - Counter(pad_keys)
        _require(not diff and not absent, f"physical multiplicity mismatch {diff}/{absent}")
        result["boards"][board] = {"pages": pages, "pcb": pcb["pcb_uuid"], "buses": dict(bus),
                                   "cross_sheet": sorted(k for k, v in bus.items() if len({q[0] for q in v})>1)}
    _require(counted == set(profile["sheets"]) and len(counted) == 9 and
             result["totals"]["devices"] == 138 and result["totals"]["nets"] == 403,
             "project scope differs")
    _require(matched == set(allowed), "unexpected approved page")
    result["totals"] = dict(result["totals"])
    result["graph_sha256"] = _hash(result["boards"])
    return result


def compare(first: Path, second: Path):
    a, b = certificate(first), certificate(second)
    _require(a["boards"] == b["boards"] and a["totals"] == b["totals"], "electrical or geometry delta")
    return {"graph_sha256": a["graph_sha256"], "before": a["labels"], "after": b["labels"],
            "counts": a["totals"], "equal": True, "native_drc": "not measured here"}
