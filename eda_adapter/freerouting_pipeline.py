"""Prepare a REAL EasyEDA 4.1 mil DSN offline. Never synthesize a routing result.

The EDA exporter already assigns one class per net. Patch its existing rule
instead of adding a second (ambiguous) power class. Re-import, pours,
connectivity and native clearance checks are separate engineering operations.
"""
from __future__ import annotations

import hashlib
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import re

from .freerouting_runner import run_freerouting

POWER = {"VBUS", "VBUS_PROT", "VSYS", "VBAT", "3V3"}
TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|[()]|[^\s()"]+')


def dsn_rule_block() -> str:
    return ("(rule (width 10.0))\n    (rule (clear 6.6))\n"
            "    (rule (clear 6.6 (type default_smd)))\n"
            "    (rule (clear 5.0 (type smd_smd)))")


def _tree(text):
    root, stack = [], []
    previous = 0
    for match in TOKEN.finditer(text):
        if text[previous:match.start()].strip():
            raise ValueError("unsupported quoting")
        previous = match.end()
        token = match[0]
        if token == "(":
            row = {"start": match.start(), "atoms": [], "children": []}
            (stack[-1]["children"] if stack else root).append(row)
            stack.append(row)
        elif token == ")":
            if not stack or not stack[-1]["atoms"]:
                raise ValueError("invalid close")
            row = stack.pop()
            row["end"] = match.end()
            row["name"] = row["atoms"][0].lower()
        elif stack:
            stack[-1]["atoms"].append(token.strip('"'))
        else:
            raise ValueError("unexpected atom")
    if stack or len(root) != 1 or text[previous:].strip():
        raise ValueError("incomplete DSN")
    return root[0]


def _children(section, name):
    return [row for row in section["children"] if row["name"] == name]


def patch_dsn(text: str) -> str:
    """Strictly handle the native, single-net-class, mil export. Fail closed on variants."""
    root = _tree(text)
    if root["name"] != "pcb" or len(_children(root, "resolution")) != 1:
        raise ValueError("not a routed-board input")
    resolution, = _children(root, "resolution")
    if resolution["atoms"][1:] != ["mil", "1000"]:
        raise ValueError("unexpected unit or resolution")
    structure, = _children(root, "structure")
    network, = _children(root, "network")
    place, = _children(root, "placement")
    library, = _children(root, "library")
    if not (_children(structure, "boundary") and len(_children(structure, "layer")) >= 2
            and _children(place, "component") and _children(library, "image")):
        raise ValueError("missing boundary, copper layers, components or footprints")
    rules = _children(structure, "rule")
    if not rules or any(len(r["children"]) != 1 or r["children"][0]["name"] not in
                        {"width", "clear", "clearance"} for r in rules):
        raise ValueError("unexpected structure rules")
    # Only drop the matched rule statements; never replace intervening geometry.
    edits = [(r["start"], r["end"], dsn_rule_block() if i == 0 else "") for i, r in enumerate(rules)]
    names = {n["atoms"][1] for n in _children(network, "net")}
    if not names or not any(_children(n, "pins") for n in _children(network, "net")):
        raise ValueError("no usable netlist")
    assigned = set()
    for cls in _children(network, "class"):
        if len(cls["atoms"]) != 3:
            raise ValueError("requires unambiguous per-net classes")
        name = cls["atoms"][2]
        if name in assigned or name not in names:
            raise ValueError("unknown or duplicated net class")
        assigned.add(name)
        rule, = _children(cls, "rule")
        if sorted(c["name"] for c in rule["children"]) not in (["clearance", "width"], ["clear", "width"]):
            raise ValueError("unexpected net overrides")
        width = 20 if name in POWER else 10
        edits.append((rule["start"], rule["end"], f"(rule (width {width}.0) (clearance 6.6))"))
    if not (names & POWER) <= assigned:
        raise ValueError("missing power-rail class")
    for start, end, replacement in sorted(edits, reverse=True):
        text = text[:start] + replacement + text[end:]
    _tree(text)
    return text


def run_pipeline(exported_dsn: str | Path, destination: str | Path) -> dict:
    """Run FreeRouting in an empty directory and retain raw logs for independent assessment."""
    source, output = Path(exported_dsn), Path(destination)
    if source.suffix.lower() != ".dsn":
        raise ValueError("export a real DSN first")
    patched = patch_dsn(source.read_text("utf-8-sig"))
    output.mkdir(parents=True, exist_ok=False)
    dsn, ses = output / "compensated.dsn", output / "result.ses"
    dsn.write_bytes(patched.encode("utf-8"))
    result = run_freerouting(dsn, output_ses=ses)
    log = result["stdout"] + "\n" + result["stderr"]
    (output / "router.log").write_text(log, encoding="utf-8")
    ses_valid = False
    if result["ok"] and ses.is_file():
        route = _tree(ses.read_text("utf-8-sig"))
        ses_valid = route["name"] == "session" and bool(_children(route, "routes"))
    return {"router_exit": result["returncode"], "session_syntax": ses_valid,
            "input_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "unrouted": None, "violations": None, "requires_native_audit": True}


# Each proof preserves two FreeRouting runs. The first is the genuine post-M3
# solve. The second verifies the projected route, including the CAD import grid.
# R5's immutable witness pins the source material, never an expected verdict.
_ROUTE_WITNESS = "def6b96b07e48e2ecb8f21b703a69b175b0ad87ffbee3a5907eb7cfb5503df3a"
_LAYERS = ("TopLayer", "BottomLayer")


def _one(node, key):
    item, = _children(node, key)
    return item


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _num(value):
    """Exact DSN decimal syntax, without scientific notation or negative zero."""
    return format(Decimal(str(value)).normalize(), "f") if value else "0"


def _coords(values):
    return " ".join(_num(v) for v in values)


def _guards(spec, polygon):
    width, height = (spec[k] / 0.0254 for k in ("width_mm", "height_mm"))
    rf = [v / 0.0254 for v in spec["rf_keepout"]]
    rectangles = {
        "RF_ANTENNA_KEEP_OUT": rf,
        "EdgeWest": [0, 0, 12, height],
        "EdgeEast": [width-12, 0, width, height],
        "EdgeSouth": [12, 0, width-12, 12],
        "EdgeNorth": [12, height-12, width-12, height],
    }
    # 5 mm diameter exclusion at each 3.2 mm mounting hole.
    offset = 3 / 0.0254
    holes = [(x, y) for x in (offset, width-offset) for y in (offset, height-offset)]
    guards = []
    for side in _LAYERS:
        for label, bounds in rectangles.items():
            args = _coords(round(x, 5) for x in bounds)
            guards.append(f"(keepout {label}_{side} (rect {side} {args}))")
        for j, (x, y) in enumerate(holes, 1):
            args = _coords(round(v, 5) for v in (5/0.0254, x, y))
            guards.append(f"(keepout MH{j}_{side} (circle {side} {args}))")
    if polygon:
        args = _coords(q for point in polygon for q in point)
        guards.append(f"(keepout PRESERVE_RS485_RETURN_BottomLayer (polygon BottomLayer 0 {args}))")
    return guards


def _ses_routes(text, board):
    """Yield each real path with its original net, via and protection flags."""
    session = _tree(text)
    routes = _one(session, "routes")
    _require(session["atoms"] == ["session", board]
             and _one(session, "base_design")["atoms"] == ["base_design", board]
             and _one(routes, "resolution")["atoms"] == ["resolution", "mil", "1000"],
             "SES board or resolution changed")
    via = _one(_one(routes, "library_out"), "padstack")
    _require(via["atoms"] == ["padstack", "via0"]
             and sorted(_one(v, "circle")["atoms"] for v in via["children"]) ==
             sorted(["circle", layer, "24000", "0", "0"] for layer in _LAYERS),
             "unexpected via stack")
    for net in _one(routes, "network_out")["children"]:
        tag, name = net["atoms"]
        _require(tag == "net" and name, "invalid SES net")
        for row in net["children"]:
            if row["name"] == "via":
                _, ident, x, y = row["atoms"]
                _require(ident == "via0" and not row["children"], "unexpected via")
                yield name, 0, 24, [Decimal(x), Decimal(y)], False
            else:
                _require(row["name"] == "wire" and all(
                    e["name"] == "path" or e["atoms"] == ["type", "protect"] for e in row["children"]
                ), "unexpected wire")
                _, side, width, *coords = _one(row, "path")["atoms"]
                _require(len(coords) >= 4 and len(coords) % 2 == 0, "incomplete wire")
                yield (name, _LAYERS.index(side)+1, Decimal(width)/1000, list(map(Decimal, coords)),
                       bool(_children(row, "type")))


def _wire(net, layer, width, coords, protected):
    suffix = " (type protect)" if protected else ""
    return f"(wire (path {_LAYERS[layer-1]} {_num(width)} {_coords(coords)}) (net {net}){suffix})"


def _inject(text, guards, wires, *, seeded=False):
    doc = _tree(text)
    struct, wiring = _one(doc, "structure"), _one(doc, "wiring")
    _require(not wiring["children"] and not _children(struct, "keepout"), "already routed input")
    start = wiring["end"]-1 if seeded else wiring["start"]+len("(wiring")
    text = text[:start] + "\n  " + "\n  ".join(wires) + "\n " + text[wiring["end"]-1:]
    pos = struct["end"]-1
    return text[:pos] + "\n  " + "\n  ".join(guards) + "\n " + text[pos:]


def _grid_wires(routes, projection):
    """Replay the retained Z3/HiGHS axis assignment on actual initial SES nodes.

    Keys are (net, x, y) in 0.0005 mil units. Values are integer ticks of 0.1
    mil. Require coverage both ways so no unattached, invented node can enter.
    """
    axes = projection["axis_solution"]
    solution = {tuple(key): xy for key, xy in axes}
    plan = projection["plan"]
    _require(plan["grid_mil"] == 0.1 and len(solution) == len(axes) == plan["node_count"],
             "incomplete grid solution")
    used, lines, vias, collapsed, protected_indices = set(), [], [], [], []
    index = 0
    for net, layer, width, coords, protected in routes:
        vertices = []
        for x, y in zip(coords[::2], coords[1::2]):
            key = (net, 2*x, 2*y)
            q = solution[key]
            used.add(key)
            _require(len(q) == 2 and all(type(a) is int for a in q), "non-integer grid vertex")
            vertices.append([v/10 for v in q])
        if not layer:
            vias.append([net, width, *vertices[0]])
            continue
        for a, b in zip(vertices, vertices[1:]):
            if a == b:
                collapsed.append(index)
            else:
                if protected:
                    protected_indices.append(len(lines))
                lines.append([net, layer, int(width), *a, *b])
            index += 1
    motion = [abs(v*200-old) for key, q in solution.items() for v, old in zip(q, key[1:])]
    _require(used == solution.keys() and collapsed == plan["collapsed_segment_index"]
             and protected_indices == plan["protected_segments"]
             and max(motion)/2000 == plan["motion_linf_mil"] and sum(motion)/2000 == plan["motion_l1_mil"]
             and lines == projection["raw_lines"] and vias == projection["raw_vias"],
             "grid projection differs from the solver witness")
    return lines, vias, protected_indices


def _grid_dsn(patched, spec, lines, vias, protected, polygon):
    wires = [_wire(net, layer, width, pts, i in protected)
             for i, (net, layer, width, *pts) in enumerate(lines)]
    wires.extend(f"(via via0 {_coords((x, y))} (net {net}))" for net, _, x, y in vias)
    return _inject(patched, _guards(spec, polygon), wires)


def _close_hub_join(lines, join):
    """Merge the 0.1 mil RS485_DE stub at the diagonal/horizontal intersection."""
    i = lines.index(join["old"][0])
    a, b, c = lines[i:i+3]
    _require([a, b, c] == join["old"] and a[:3] == b[:3] == c[:3] == ["RS485_DE", 2, 10]
             and a[5:] == b[3:5] and b[5:] == c[3:5] and c[4] == c[6]
             and b[3] == b[5] and round(b[6]-b[4], 5) == 0.1 and a[3]+a[4] == a[5]+a[6],
             "unexpected Hub join")
    knee = [round(a[3]+a[4]-c[6], 1), c[6]]
    replacement = [[*a[:5], *knee], [*c[:3], *knee, *c[5:]]]
    _require(replacement == join["new"], "Hub join does not preserve endpoints")
    lines[i:i+3] = replacement


def _rebase_pins(text, state):
    """Snap connected pad origins; subtract the same vector from every vertex."""
    root = _tree(text)
    library = _one(root, "library")
    stacks = {p["atoms"][1]: p for p in _children(library, "padstack")}
    names = {pin.removeprefix("u1-"): n["atoms"][1]
             for n in _children(_one(root, "network"), "net")
             for pin in _one(n, "pins")["atoms"][1:]}
    edits, new_stacks, shifts = [], [], {}
    for pin in _children(_one(library, "image"), "pin"):
        _, stack, ref, x, y = pin["atoms"]
        initial = list(map(Decimal, (x, y)))
        aligned = [v.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP) for v in initial]
        if ref not in names or initial == aligned:
            continue
        label = "W4grid_" + ref
        shifts[ref] = {"stack": stack, "from": [x, y], "to": list(map(_num, aligned)),
                       "projection": label, "net": names[ref]}
        shape = _one(_one(stacks[stack], "shape"), "polygon")
        kind, layer, width, *vertices = shape["atoms"]
        _require(layer == "TopLayer" and len(vertices) % 2 == 0, "unexpected land geometry")
        delta = [old-new for old, new in zip(initial, aligned)]
        moved = _coords(Decimal(v)+delta[k % 2] for k, v in enumerate(vertices))
        edits.append((pin["start"], pin["end"], f"(pin {label} {ref} {_coords(aligned)})"))
        new_stacks.append(f"(padstack {label} (shape ({kind} {layer} {width} {moved})))")
    _require(shifts == state["rebased_only"] and len(shifts) == state["rebase_count"],
             "incorrect coincident pin projection")
    pos = library["end"]-1
    text = text[:pos] + "\n  " + "\n  ".join(new_stacks) + "\n  " + text[pos:]
    for start, end, replacement in reversed(edits):
        text = text[:start] + replacement + text[end:]
    return text


def prepare_compensated_dsn(export: str, proof: Path) -> str:
    """Replay post-drill DSN → first SES → 0.1 mil grid → verified router input.

    The retained solver assignment is a required input. No solver or EDA is
    invoked here. This function never reads the expected compensated DSN.
    """
    from .pcb_layout_engine import BOARD_GEOMETRY

    board = proof.name
    spec = BOARD_GEOMETRY[board]
    prep = json.loads((proof/"initial-invocation.json").read_bytes())["source"]
    projection = json.loads((proof/"projected.json").read_bytes())
    state = json.loads((proof/"invocation.json").read_bytes())["source"]
    _require(_tree(export)["atoms"] == ["PCB", board]
             and _digest(export.encode()) == prep["base_native_dsn"], "wrong native export")
    patched = patch_dsn(export)
    routes = list(_ses_routes((proof/"initial.ses").read_text("utf-8"), board))
    seeds = []
    for net, layer, width, coords, protected in reversed(routes):
        if not protected:
            continue
        pts = [v/1000 for v in coords]
        if net in {"RS485_A", "RS485_B"}:
            # Reinstate the on-line termination pad vertex merged by FreeRouting.
            pts = [v for pair in prep["grid_bound_pair"][net]["expected_after"] for v in pair]
        seeds.append(_wire(net, layer, width, pts, True))
    initial = _inject(patched, _guards(spec, prep.get("return_polygon_mil")), seeds, seeded=True)
    _require(_digest(initial.encode()) == prep["new_input"], "initial guard/seed replay differs")
    lines, vias, protected = _grid_wires(routes, projection)
    polygon = projection["plan"].get("return_polygon_mil")
    lattice = _grid_dsn(patched, spec, lines, vias, protected, polygon)
    _require(_digest(lattice.encode()) == state["layout_rebased_from"], "lattice replay differs")
    if board == "PCB1":
        _close_hub_join(lines, state["join"])
        lattice = _grid_dsn(patched, spec, lines, vias, protected, polygon)
    return _rebase_pins(lattice, state)


def _canonical_copper(lines, vias):
    """Merge only collinear contacts on identical nets, layers and widths."""
    groups = {}
    for net, layer, width, x, y, x2, y2 in lines:
        _require(net and layer in (1, 2) and width in (10000, 16000, 20000) and (x, y) != (x2, y2),
                 "invalid route primitive")
        if x == x2:
            axis, offset, p, q = "V", x, y, y2
        elif y == y2:
            axis, offset, p, q = "H", y, x, x2
        elif x2-x == y2-y:
            axis, offset, p, q = "D+", y-x, x, x2
        elif x2-x == y-y2:
            axis, offset, p, q = "D-", y+x, x, x2
        else:
            raise ValueError("non-octilinear routing")
        key = (net, layer, width, axis, offset)
        groups.setdefault(key, []).append((min(p, q), max(p, q)))
    _require(groups and vias and len(vias) == len(set(vias)), "missing or duplicate copper")
    normalized = []
    for key, intervals in sorted(groups.items()):
        merged = []
        for a, b in sorted(intervals):
            _require(not merged or a >= merged[-1][1], "overlapping traces")
            if merged and a == merged[-1][1]:
                merged[-1][1] = b
            else:
                merged.append([a, b])
        normalized.append([key, merged])
    return _digest(json.dumps([normalized, sorted(vias)], separators=(",", ":")).encode())


def _integer(value):
    _require(value == int(value), "sub-resolution copper")
    return int(value)


def _ses_copper(text, board):
    lines, vias = [], []
    for net, layer, width, coords, _ in _ses_routes(text, board):
        xy = [_integer(v) for v in coords]
        if layer:
            lines.extend((net, layer, _integer(width*1000), *xy[k:k+4]) for k in range(0, len(xy)-2, 2))
        else:
            vias.append((net, width*1000, *xy))
    return _canonical_copper(lines, vias)


def _native_copper(pcb):
    from tools.eda_boundary.native_records import effective_records

    def db(value):
        return _integer(Decimal(str(value))*1000)

    lines, vias, bound = [], [], []
    for header, item in effective_records(pcb, "PCB"):
        kind = header["type"]
        if kind == "LINE":
            lines.append((item["netName"], item["layerId"], *(db(item[k]) for k in
                          ("width", "startX", "startY", "endX", "endY"))))
        if kind == "VIA":
            _require(item["viaType"] == "NORMAL" and item["holeDiameter"] == 12
                     and item["viaDiameter"] == 24, "changed via stack")
            vias.append((item["netName"], db(item["viaDiameter"]), db(item["centerX"]), db(item["centerY"])))
        if kind in ("LINE", "VIA", "PAD_NET", "FILL", "RULE"):
            bound.append((kind, header["id"], item))
    identity = json.dumps(sorted(bound), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return _canonical_copper(lines, vias), _digest(identity.encode())


def _verify_router(run, board_id, hashes, initial):
    prefix = "initial" if initial else "result"
    log = "initial.log" if initial else "router.log"
    _require(run["board"] == board_id and run["exit"] == 0 and run["source_unchanged"] is True
             and run["ses_sha256"] == hashes[prefix + ".ses"] and run["stdout_sha256"] == hashes[log]
             and run["stderr_sha256"] == _digest(b""), "router invocation mismatch")


def replay_routing(proof: Path, pcb: Path) -> dict:
    """Verify both router runs and exact SES/native copper independently of DRC."""
    from .pcb_layout_engine import BOARD_GEOMETRY

    board = pcb.stem
    _require(proof.name == board, "proof for another board")
    i = int(board.removeprefix("PCB"))
    archive = proof.parent.parent
    witness = (archive/"rg05-chain.json").read_bytes()
    _require(_digest(witness) == _ROUTE_WITNESS, "route source manifest changed")
    chain = json.loads(witness)
    record = chain["results"][BOARD_GEOMETRY[board]["name"]]
    hashes = {pcb.name: _digest(pcb.read_bytes()), "rg05-chain.json": _digest(witness)}
    for name in ("export.dsn", "initial-invocation.json", "initial.log", "initial.ses", "grid.json",
                 "projected.json", "compensated.dsn", "invocation.json", "result.ses", "router.log"):
        hashes[name] = _digest((proof/name).read_bytes())
        _require(hashes[name] in chain["bindings"].values(), f"unattested source {name}")
    _require(hashes == json.loads((proof/"binding.json").read_bytes()), "route binding changed")
    initial = json.loads((proof/"initial-invocation.json").read_bytes())
    run = json.loads((proof/"invocation.json").read_bytes())
    grid = json.loads((proof/"grid.json").read_bytes())
    _verify_router(initial, i, hashes, True)
    _verify_router(run, i, hashes, False)
    state = run["source"]
    _require(initial["cli_sha256"] == run["cli_sha256"]
             and hashes["export.dsn"] == record["native_post_m3"]
             and initial["source"]["new_input"] == grid["pre_design"] == record["dsn_patch_first"]
             and hashes["initial.ses"] == grid["pre_ses"] == state["prior_ses"] == record["first_ses"]
             and hashes["grid.json"] == state["contract"] == record["grid_contract"]
             and hashes["projected.json"] == grid["projected"]
             and grid["refined_dsn"] == state["layout_rebased_from"] == record["lattice"]
             and hashes["compensated.dsn"] == state["new_input"] == record["verified_solver_input"]
             and hashes["result.ses"] == record["accepted_session"], "routing chain mismatch")
    for file in ("initial.log", "router.log"):
        log = (proof/file).read_text("utf-8-sig")
        _require(all(re.findall(r"(?i)\b(\d+)\s+"+key+r"\b", log)[-1:] == ["0"]
                     for key in ("unrouted", "violations")), f"{file} is not clean")
    replay = prepare_compensated_dsn((proof/"export.dsn").read_text("utf-8"), proof)
    _require(replay.encode() == (proof/"compensated.dsn").read_bytes(), "DSN replay mismatch")
    native, identity = _native_copper(pcb)
    session = _ses_copper((proof/"result.ses").read_text("utf-8"), board)
    _require(native == session == record["canonical_net_layer_width_geometry"]
             and identity == record["route_padnet_fill_rule_identity"], "native copper mismatch")
    return {"ok": True, "grid_mil": 0.1, "rebased_origins": state["rebase_count"],
            "canonical_copper_sha256": native, "source_sha256": hashes[pcb.name],
            "compensated_sha256": hashes["compensated.dsn"], "ses_sha256": hashes["result.ses"],
            "initial_router_log_sha256": hashes["initial.log"], "validation_log_sha256": hashes["router.log"]}
