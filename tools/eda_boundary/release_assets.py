"""Offline source-bound evidence checks. Never treat a filename as proof."""
from __future__ import annotations

from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
import math
import hashlib
import json
from pathlib import Path
import re
import struct
from zipfile import ZipFile
import zlib

from eda_adapter.sch_multipage import PAGE_ALLOCATION
from tools.eda_boundary.native_records import effective_records, stream
from tools.eda_boundary.validate_eprj3_bundle import validate_bundle
from tools.eda_boundary.verify_isolated_staging import check_drc
from tools.eda_boundary.verify_schematic_geometry import audit_schematics
from wish2care.audit.epcb_parser import parse_epcb2


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def strict_bundle(stage, archive):
    r6 = (archive / "r6-captures/readback.json").is_file()
    if r6:
        from tools.eda_boundary.native_r6_review import read, PROOF
        proof = read(archive / "r6-captures/readback.json", PROOF)
        record = read(archive / "strict-format-r6.json", proof["format_sha256"])
    else:
        record = json.loads((archive / "strict-format-native-r2.json").read_bytes())
    bundle = validate_bundle(stage)
    docs = {p.relative_to(stage).as_posix(): p for p in stage.rglob("*")
            if p.suffix in {".epcb2", ".esch2", ".epan2"}}
    errors, summary = [], {}
    if (record.get("args") != ["format", "validate", "--file", "{absolute_source_path}", "--lenient", "false"]
            or record.get("version") != "4.1.126"
            or record.get("app_sha256") != "6595d03d5a4416fd7390bb07269384df3151a276d9aa2f345e2babed9f0633f4"):
        errors.append("wrong invocation or unpinned CLI")
    if len(docs) != 13 or Counter(r["path"] for r in record["files"]) != Counter(docs.keys()):
        errors.append("missing, unexpected or duplicate file results")
    for row in record["files"]:
        rel = row["path"]
        if rel not in docs:
            continue
        file = docs[rel]
        raw = row["raw"]
        value = raw["value"]
        source, counts = value["input"], value["summary"]
        digest = sha(file)
        valid = (row["after"] == digest == row["input_sha256_after"]
                 and source["kind"] == "file" and source["bytes"] == file.stat().st_size
                 and source["path"].replace("\\", "/").endswith("/" + rel)
                 and row["exitCode"] == 0 and raw["ok"] is True and value["ok"] is True
                 and row["outer_ok"] is True and row["value_ok"] is True and counts["error"] == 0
                 and (not r6 or counts["warning"] == 0))
        if not valid:
            errors.append(rel)
        summary[rel] = {"valid": valid, "sha256": digest, "errors": counts["error"],
                        "warnings": counts["warning"], "reuse": row.get("reused_from")}
    return {"ok": bundle["ok"] and not errors, "files": summary, "errors": errors,
            "missing_uuids": bundle.get("missing_uuids"), "bundle_ok": bundle["ok"],
            "scope": "exact bytes and captured native CLI raw replies, not DRC"}


def _decode_rgb(raw, w, h, channels):
    """Reverse all five filters, composite RGBA on a light background, sample visible colors."""
    prev = bytearray(w * channels)
    colors, total, squares, count = Counter(), 0, 0, 0
    for y in range(h):
        pos = y * (len(prev) + 1)
        method, row = raw[pos], bytearray(raw[pos+1:pos+1+len(prev)])
        if method not in range(5):
            raise ValueError("unknown PNG row filter")
        if method:
            for i, residual in enumerate(row):
                a = row[i-channels] if i >= channels else 0
                b = prev[i]
                c = prev[i-channels] if i >= channels else 0
                if method == 4:
                    p = a + b - c
                    da, db, dc = abs(p-a), abs(p-b), abs(p-c)
                    prediction = a if da <= db and da <= dc else b if db <= dc else c
                else:
                    prediction = (0, a, b, (a+b)//2)[method]
                row[i] = (residual + prediction) & 255
        prev = row
        if y <= 3 or y >= h-4:
            continue
        for i in range(4*channels, (w-4)*channels, 5*channels):
            alpha = row[i+3] if channels == 4 else 255
            rgb = tuple((v*alpha + (255-alpha)*255)//255 for v in row[i:i+3])
            colors[rgb] += 1
            value = sum(rgb) / 3
            total += value
            squares += value**2
            count += 1
    return len(colors), round(squares/count - (total/count)**2, 4)


def png(file, *, panel=False):
    data = file.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise ValueError(f"{file.name}: missing PNG signature")
    w, h, bits, mode, compression, filtering, interlace = struct.unpack(">IIBBBBB", data[16:29])
    if (not 32 <= w <= 10000 or not 32 <= h <= 10000 or bits != 8 or mode not in (2, 6)
            or w*h > 24_000_000 or compression or filtering or interlace):
        raise ValueError(f"{file.name}: unsupported PNG structure")
    chunks, end, seen = [], 8, False
    while end < len(data):
        n, key = struct.unpack(">I4s", data[end:end+8])
        body = data[end+8:end+8+n]
        end += n+12
        if zlib.crc32(key+body) != int.from_bytes(data[end-4:end], "big"):
            raise ValueError("PNG chunk CRC mismatch")
        if key == b"IDAT":
            chunks.append(body)
        elif key == b"IEND":
            seen = True
            break
    channels = 3 if mode == 2 else 4
    expected = h * (1 + w*channels)
    inflater = zlib.decompressobj()
    raw = inflater.decompress(b"".join(chunks), expected+1)
    if not seen or end != len(data) or not inflater.eof or len(raw) != expected:
        raise ValueError("incomplete pixel data")
    result = {"dimensions": [w, h], "sha256": sha(file), "ok": True}
    if panel:
        colors, var = _decode_rgb(raw, w, h, channels)
        result.update(visible_colors=colors, pixel_variance=var, ok=colors >= 4 and var > 1)
    return result


# The R5 full-sheet view measured ~32 px for each corner along a 363 px,
# 200 mm carrier. Reserve 20 mm to cover the red press marks and raster error.
_CLAMP_MM = 20
_PANEL_MM = .254


def _panel_shape(path):
    """Return bounds in positive-up sheet coordinates, in native 0.01 inches.

    The generated cuts are circles (two half arcs) or rounded rectangles
    (four lines and four quarter arcs). Check both closure and arc geometry.
    """
    x, y = path[:2]
    if len(path) == 19:
        r = path[3]
        arc = ["A", r, r, 0, 1, path[7]]
        expected = [x, y, *arc, x - 2*r, y, *arc, x, y, "Z"]
        bounds = x - 2*r, -y-r, x, -y+r
        if path[7] not in (0, 1):
            raise ValueError("invalid circle winding")
    elif len(path) == 47:
        r = path[6]
        right, top = path[11], path[23]
        arc = ["A", r, r, 0, 0, 0]
        expected = [x, y, "L", right-r, y, *arc, right, y-r,
                    "L", right, top+r, *arc, right-r, top,
                    "L", x, top, *arc, x-r, top+r,
                    "L", x-r, y-r, *arc, x, y, "Z"]
        bounds = x-r, -y, right, -top
        if right-x <= r or y-top <= 2*r:
            raise ValueError("degenerate outline")
    else:
        raise ValueError("unsupported panel contour")
    if r <= 0 or any(a != b if isinstance(b, str) else not math.isclose(a, b, abs_tol=.00001)
                     for a, b in zip(path, expected)):
        raise ValueError("open or deformed panel contour")
    return bounds


def _panel_geometry(records, board):
    from eda_adapter.pcb_layout_engine import mounting_cuts
    from wish2care.pcb_projection import project_pcb

    canvas, = [v for h, v in records if h["type"] == "CANVAS"]
    dims = [canvas["width"], canvas["height"]]
    if (dims != ["200mm", "300mm"] or [canvas["orderWidth"], canvas["orderHeight"]] != ["85mm", "60mm"]
            or canvas["originX"] != 0 or canvas["originY"] != 0):
        raise ValueError("unexpected carrier or order dimensions")
    features, layers, count = {}, set(), 0
    for h, part in records:
        kind = h["type"]
        if kind not in ("POLY", "STRING"):
            continue
        count += 1
        layers.add(part["layer"])
        name = part["name"]
        a, b, tx, c, d, ty = part["matrix"]
        if (not part["valid"] or not part["visible"] or part["opacity"] <= 0
                or part["rotation"] or [a, b, c, d] != [1, 0, 0, 1]):
            raise ValueError("hidden or unsupported panel transform " + name)
        if kind == "POLY":
            if name in features or not part["autoClose"] or not part["ploys"]:
                raise ValueError("ambiguous panel shape " + name)
            bounds = [_panel_shape(loop) for loop in part["ploys"]]
            ext = part["strokeWidth"]/2 if part["displayStroke"] else 0
            if part["layer"] != 1 and (len(bounds) != 1 or not part["displayStroke"]):
                raise ValueError("invalid functional contour " + name)
        else:
            if part["layer"] != 1 or not part["path"]:
                raise ValueError("unbound glyph " + name)
            points = [(x, -y) for ring in part["path"] for x, y in zip(ring[::3], ring[1::3])]
            xs, ys = zip(*points)
            bounds = [(min(xs), min(ys), max(xs), max(ys))]
            ext = 0
        for i, (x0, y0, x1, y1) in enumerate(bounds):
            left, bottom = (x0+tx)*_PANEL_MM, (y0+ty)*_PANEL_MM
            right, top = (x1+tx)*_PANEL_MM, (y1+ty)*_PANEL_MM
            dx = min(left, 200-right) - ext*_PANEL_MM
            dy = min(bottom, 300-top) - ext*_PANEL_MM
            if not (min(dx, dy) >= 0 and max(dx, dy) > _CLAMP_MM):
                raise ValueError("sheet edge or clamp intrusion " + name)
            if kind == "POLY" and i == 0:
                features[name] = (part["layer"], left, bottom, right, top)
    if sorted(layers) != [1, 2, 3, 4, 7] or count < 25:
        raise ValueError("incomplete panel layers")
    layer, x0, y0, x1, y1 = features["BoardOutline"]
    size = [x1-x0, y1-y0]
    if (layer != 3 or sum(p[0] == 3 for p in features.values()) != 1
            or abs(size[0]-85) > .05 or abs(size[1]-60) > .05):
        raise ValueError("wrong finished outline")
    cuts = mounting_cuts(effective_records(board, "PCB"), 85, 60)
    if len(cuts) != 4:
        raise ValueError("missing PCB1 mounting cuts")
    ref_xy = {p["ref"]: (p["x"], p["y"]) for p in project_pcb(board)["components"]}
    errors = {}

    def center(name, layer_id, diameter):
        lid, l, b, r, t = features[name]
        if lid != layer_id or max(abs(r-l-diameter), abs(t-b-diameter)) > .05:
            raise ValueError("wrong layer or diameter " + name)
        return ((l+r)/2-x0, (b+t)/2-y0)

    for i in range(1, 5):
        name = f"M3_HOLE_{i}"
        point = center(name, 4, 3.2)
        cut = min(cuts, key=lambda v: math.dist(v["center_mm"], point))
        cuts.remove(cut)
        errors[name] = math.dist(point, cut["center_mm"])
    for ref, name, lid, diameter in (("SW1", "ACK_BUN", 7, 14), ("LED1", "LED1_SAFE_WINDOW", 2, 4),
                                     ("LED2", "LED2_ALERT_WINDOW", 2, 4), ("BZ1", "BZ1_SOUND_1", 4, 1.6)):
        errors[ref] = math.dist(center(name, lid, diameter), ref_xy[ref])
    for i in range(6):
        angle = math.pi*i/3
        x, y = ref_xy["BZ1"]
        target = (x+3*math.cos(angle), y+3*math.sin(angle))
        name = f"BZ1_SOUND_{i+2}"
        errors[name] = math.dist(center(name, 4, 1.6), target)
    if not max(errors.values()) <= .10:
        raise ValueError("PCB1 registration error " + max(errors, key=errors.get))
    return {"canvas": dims, "layers": sorted(layers), "primitives": count,
            "finished_mm": [round(v, 6) for v in size], "corner_reserve_mm": _CLAMP_MM,
            "clamp_intrusion": [], "anchor_error_mm": {k: round(v, 6) for k, v in errors.items()},
            "pcb1_sha256": sha(board)}


def panel_report(stage, archive):
    panel = stage / "panel/CareCore-Overlay.epan2"
    try:
        report = _panel_geometry(effective_records(panel, "PANEL"), stage / "pcb/PCB1.epcb2")
    except (IndexError, ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}
    image = png(archive / "panel.png", panel=True)
    bound = source_bound(archive, stage, "panel.png", [panel])
    ready = False
    if (archive / "r6-captures/readback.json").is_file():
        from tools.eda_boundary.native_r6_review import status
        ready = status(stage, archive)[0]["capture"] == "R6"
    elif (archive / "native-visible-r2.json").is_file():
        from tools.eda_boundary.native_review import captured_session, _receipt
        proof, _ = captured_session(stage, archive)
        tab = _receipt(archive, proof, "CareCore-Overlay-focus")
        current = json.loads(next(stage.glob("*.eprj3")).read_bytes())["profile"]["panels"]
        ready = (set(current) == {proof["panel"]["uid"]} and tab == proof["panel"]["tab"]
                 and all(tab.get(k) is True for k in ("opened", "owned", "focused", "ready")))
    return {**report, "ok": image["ok"] and max(image["dimensions"]) >= 1600 and bound and ready
            and b"\r" not in panel.read_bytes(), "image": image,
            "native_tab_ready": ready, "export_bound_to_source": bound}


def source_bound(archive, stage, relative, sources):
    """Require the exporter's receipt, actual input bytes and actual output bytes."""
    provenance = archive / "native-exports.json"
    target = archive / relative
    if not provenance.is_file() or not target.is_file():
        return False
    entry = json.loads(provenance.read_bytes()).get("exports", {}).get(relative, {})
    inputs = {p.relative_to(stage).as_posix(): sha(p) for p in sources}
    return (entry.get("inputs") == inputs and entry.get("sha256") == sha(target)
            and entry.get("exitCode") == 0 and entry.get("outer_ok") is True
            and entry.get("native") is True and len(inputs) > 0)


def _sheet_path(archive, basename):
    if (archive / "native-visible-r2.json").exists():
        return "native-review-r2/" + basename
    return basename


def sheet_images(stage, archive):
    """Separate genuine exports from visual acceptance. Never fall back on stale flat copies."""
    from tools.eda_boundary.native_review import captured_session
    from tools.eda_boundary.verify_isolated_staging import unpack_sheets
    from zipfile import BadZipFile

    images, bad = {}, []
    if (archive / "r6-captures/readback.json").is_file():
        from tools.eda_boundary.native_r6_review import status
        try:
            observed, _ = status(stage, archive)
            for board, pages in PAGE_ALLOCATION.items():
                for title, _ in pages:
                    name = board + "-" + title + ".png"
                    image = png(archive / name)
                    images[name] = image["sha256"]
                    if max(image["dimensions"]) < 2400:
                        bad.append(name)
            complete = not bad and len(images) == len(set(images.values())) == 9
            return {"ok": complete, "capture_complete": complete, "files": len(images),
                    "unique_png": len(set(images.values())), "stale_or_unproven": bad,
                    "visual_review": observed["visual"], "independent_review": "pending",
                    "source": "r6-captures/"}
        except (BadZipFile, OSError, ValueError, KeyError, RuntimeError, TypeError) as exc:
            return {"ok": False, "capture_complete": False, "stale_or_unproven": [str(exc)[:140]]}
    visible = (archive / "native-visible-r2.json").is_file()
    proof = exports = profile = {}
    try:
        if visible:
            proof, _ = captured_session(stage, archive)
            manifest = archive / "native-exports.json"
            if sha(manifest) != proof["exports_sha256"]:
                raise ValueError("changed native image receipts")
            exports = json.loads(manifest.read_bytes())["exports"]
            profile = json.loads(next(stage.glob("*.eprj3")).read_bytes())["profile"]
        for i, (board, pages) in enumerate(PAGE_ALLOCATION.items(), 1):
            aggregate = archive / (board + "-schematic.png")
            old_hash = sha(aggregate) if aggregate.exists() else None
            if visible:
                parent, = [k for k, v in profile["schematics"].items()
                           if profile["boards"][v["board"]]["title"] == board]
                titles = {k: v["title"] for k, v in profile["sheets"].items() if v["schematic_uuid"] == parent}
                if set(titles.values()) != {p[0] for p in pages} or len(titles) != len(pages):
                    raise ValueError("board/page ownership mismatch")
                compressed = archive / "native-review-r2" / (board + ".zip")
                archive_sha = sha(compressed)
                if compressed.stat().st_size > 64_000_000:
                    raise ValueError("oversized schematic archive")
                originals = unpack_sheets(compressed.read_bytes(), titles)
                export_call = proof["checks"][board + "-native-images"]
                if export_call["exit"] != 0 or export_call["outer_ok"] is not True:
                    raise ValueError("failed native export")
            for title, _ in pages:
                name = _sheet_path(archive, board + "-" + title + ".png")
                file = archive / name
                source = stage / "sch" / f"Schematic{i}" / (title + ".esch2")
                if not file.is_file():
                    bad.append(name)
                    continue
                image = png(file)
                digest = image["sha256"]
                images[name] = digest
                if (digest == old_hash or max(image["dimensions"]) < 2400
                        or not source_bound(archive, stage, name, [source])):
                    bad.append(name)
                    continue
                if visible:
                    entry = exports[name]
                    uid, = [k for k, v in titles.items() if v == title]
                    if (entry["docUUID"] != uid or entry["focused_document"] not in titles
                            or entry["archive_sha256"] != archive_sha or entry["board"] != board
                            or entry["dimensions"] != image["dimensions"] or originals[uid] != file.read_bytes()
                            or proof["results"][uid]["image_sha256"] != digest):
                        bad.append(name)
        if visible and set(images) != set(exports):
            raise ValueError("incomplete or extra sheet receipt")
    except (BadZipFile, OSError, ValueError, KeyError, StopIteration, RuntimeError, TypeError, AttributeError) as exc:
        bad.append(type(exc).__name__ + ": " + str(exc)[:140])
    complete = visible and len(images) == len(set(images.values())) == 9 and not bad
    visual = proof.get("visual", {})
    approved = (complete and visual.get("status") == "PASS"
                and all(v.get("visual") == "PASS" for v in exports.values()))
    return {"ok": approved, "capture_complete": complete, "files": len(images),
            "unique_png": len(set(images.values())), "stale_or_unproven": bad,
            "visual_review": visual.get("status", "NOT RUN"), "visual_reason": visual.get("reason"),
            "source": "native-review-r2/" if visible else "legacy flat files"}


def schematic_report(stage, archive, family):
    from wish2care.catalog import CATALOG
    geometry = audit_schematics(stage, require_r6=(archive / "r6-captures/readback.json").is_file())
    nets = {}
    for i, board in enumerate(family.boards, 1):
        pcb = parse_epcb2(stage / "pcb" / f"PCB{i}.epcb2")
        pcb_map = {f"{p['ref']}.{k}": v for p in pcb["components"] for k, v in p["pin_nets"].items() if v}
        expected = {pin: net.name for net in board.nets for pin in net.pins}
        delta = {p: {"design": expected.get(p), "pcb": pcb_map.get(p)}
                 for p in sorted(set(expected) | set(pcb_map)) if expected.get(p) != pcb_map.get(p)}
        desired = {c.ref: CATALOG[c.catalog_id]["lcsc_id"] for c in board.components}
        current = {p["ref"]: p["lcsc_id"] for p in pcb["components"] if p.get("device_binding") == "embedded-device"}
        parts = {r: {"pcb": current.get(r), "design": desired.get(r)}
                 for r in sorted(desired.keys() | current.keys()) if current.get(r) != desired.get(r)}
        nets[board.name] = {"endpoints": len(expected), "actual": len(pcb_map), "delta": delta,
                            "material_delta": parts, "device_errors": pcb["errors"],
                            "errors": geometry["boards"][board.name]["errors"],
                            "refs_per_page": [len(page["refs"]) for page in geometry["boards"][board.name]["pages"]]}
    pages = sheet_images(stage, archive)
    drc = check_drc(stage, archive, "SCH_PAGE")
    parity = ([r["endpoints"] for r in nets.values()] == [188, 87, 128]
              and not any(r["delta"] for r in nets.values()))
    materials = all(not b["material_delta"] and not b["device_errors"] for b in nets.values())
    return {"ok": geometry["ok"] and parity and materials and drc["ok"] and pages["ok"]
            and len(list(stage.rglob("*.esch2"))) == 9, "geometry": geometry["ok"],
            "net_parity": parity, "device_parity": materials, "boards": nets, "drc": drc, "images": pages}


# The 4.1.126 exporter writes this small static vendor help page even for
# unrelated boards. Count it separately, never as CAD evidence or a plot.
_NOTICE_NAME = "PCB\u4e0b\u5355\u5fc5\u8bfb.txt"
_NOTICE_SHA = "dcb3ee1c645c17a009d70726ad9ab708b68a074556fabcf75a4a059d3b43ec59"


def _gerber_members(path, errors):
    """Read the flat native bundle, not an arbitrary extraction tree."""
    with ZipFile(path) as archive:
        files = archive.infolist()
        if (len(files) > 512 or any(f.file_size > 32_000_000 for f in files)
                or sum(f.file_size for f in files) > 120_000_000):
            raise ValueError("unexpectedly large archive")
        seen, members = set(), {}
        for entry in files:
            name = entry.filename
            if (not name or entry.orig_filename != name or name.endswith((" ", "."))
                    or re.search(r'[\\/\x00-\x1f:]', name) or entry.is_dir()
                    or (entry.external_attr >> 16) & 0o170000 not in (0, 0o100000)):
                errors.append("unsafe ZIP member")
                continue
            if name.casefold() in seen:
                errors.append("ambiguous ZIP member")
                continue
            seen.add(name.casefold())
            data = archive.read(entry)
            if name.casefold() == _NOTICE_NAME.casefold():
                if name != _NOTICE_NAME or len(data) != 94 or hashlib.sha256(data).hexdigest() != _NOTICE_SHA:
                    errors.append("unexpected vendor notice")
            members[name] = data
        return members


# Only these library lip segments may project beyond the board. Local mil
# endpoints are pinned as well as the primitive ID, to reject edited outlines.
_LIPS = {
    "J1": ("C167321", "86806a4deba74133", 270, {
        "e2": [170.1, -205.4, "L", -170.1, -205.4],
        "e8": [170.1, -205.4, "L", 170.1, -147.5],
        "e10": [-170.1, -205.4, "L", -170.1, -147.5],
    }),
    "J5": ("C128989", "fa26e37eceaf96ba", 180, {
        "e3": [-98, 310.3, "L", -98, 230.3],
        "e4": [102, 310.3, "L", 102, 230.3],
        "e5": [-98, 310.3, "L", 102, 310.3],
    }),
}
_Q = 100_000  # %FSLAX45Y45*%, millimetres
_DRAW = re.compile(r"G0([123])X(-?\d+)Y(-?\d+)(?:I(-?\d+)J(-?\d+))?D0([12])\*")


def _quantize(mil):
    return int((Decimal(str(mil))*2540).to_integral_value(rounding=ROUND_HALF_UP))


def _silk_source(board):
    """Bind approved assembly-edge strokes to actual device and footprint records."""
    records = effective_records(board, "PCB")
    path, = [v["path"] for h, v in records if h["type"] == "POLY" and v["layerId"] == 11]
    w, h = path[5:7]
    if path != [0, 0, "L", 0, h, w, h, w, 0, 0, 0] or min(w, h) <= 0:
        raise ValueError("unsupported native board contour")
    devices, polys, props, allowed = {}, {}, {}, {}
    for header, body in stream(board):
        if header["type"] == "DOCHEAD":
            doc, uid = body["docType"], body["uuid"]
        elif doc == "DEVICE" and header["type"] == "META":
            devices[uid] = body["attributes"]
        elif doc == "FOOTPRINT" and header["type"] == "POLY":
            polys[uid, header["id"]] = body
    for header, body in records:
        if header["type"] == "ATTR":
            props.setdefault(body["parentId"], {})[body["key"]] = body["value"]
    for header, part in records:
        if header["type"] != "COMPONENT":
            continue
        fields = {**part["attrs"], **props[header["id"]]}
        ref = fields["Designator"]
        if ref not in _LIPS:
            continue
        sku, fp, angle, shapes = _LIPS[ref]
        meta = devices[fields["Device"]]
        if (meta["Supplier Part"] != sku or (fields.get("Supplier Part") or sku) != sku
                or meta["Footprint"] != fp or (fields.get("Footprint") or fp) != fp
                or part["layerId"] != 1 or part["angle"] != angle):
            continue

        def world(x, y):
            dx, dy = (y, -x) if angle == 270 else (-x, -y)
            return (_quantize(Decimal(str(part["x"])) + Decimal(str(dx))),
                    _quantize(Decimal(str(part["y"])) + Decimal(str(dy))))

        for ident, expected in shapes.items():
            line = polys[fp, ident]
            if line["path"] != expected or line["layerId"] != 3 or line["width"] != 10:
                raise ValueError("changed mating lip " + ref + "/" + ident)
            key = tuple(sorted((world(*expected[:2]), world(*expected[-2:]))))
            allowed[key] = (ref, sku, ident, _quantize(line["width"]))
    return (_quantize(w), _quantize(h)), allowed


def _strokes(data, layer):
    """Parse the 4.1.126 absolute XY plot dialect. Never skip unknown geometry."""
    lines = data.decode("ascii").strip().splitlines()
    if (lines[0] != f"G04 Layer: {layer}Layer*" or lines[-1] != "M02*"
            or lines.count("%FSLAX45Y45*%") != 1 or lines.count("%MOMM*%") != 1):
        raise ValueError("incompatible Gerber header")
    widths, width, section, prev = {}, None, None, None
    region = clear = False
    for line in lines[:-1]:
        if not line or line in ("%FSLAX45Y45*%", "%MOMM*%", "G75*"):
            continue
        if line.startswith("G04 ") and line.count("*") == 1 and line.endswith("*"):
            if line.endswith(" Start*") or line.endswith(" End*"):
                section = line.split()[1] if line.endswith(" Start*") else None
            continue
        define = re.fullmatch(r"%ADD(\d+)C,(\d+(?:\.\d+)?)\*%", line)
        if define:
            size = Decimal(define[2])*_Q
            if define[1] in widths or size <= 0 or size != int(size):
                raise ValueError("invalid circular aperture")
            widths[define[1]] = int(size)
            continue
        select = re.fullmatch(r"G54D(\d+)\*", line)
        if select:
            width = widths[select[1]]
            continue
        if line in ("G36*", "G37*"):
            if region == (line == "G36*"):
                raise ValueError("invalid region")
            region = not region
            prev = None
            continue
        if line in ("%LPC*%", "%LPD*%"):
            clear = line == "%LPC*%"
            continue
        match = _DRAW.fullmatch(line)
        if not match or (match[1] == "1") != (match[4] is None):
            raise ValueError("unknown plot instruction " + line[:60])
        now = int(match[2]), int(match[3])
        if match[6] == "1":
            if prev is None or not (region or width):
                raise ValueError("draw with no origin or aperture")
            arc = None if match[1] == "1" else (int(match[4]), int(match[5]), match[1] == "3")
            yield section, prev, now, arc, 0 if region else width, clear
        prev = now
    if region or clear:
        raise ValueError("unclosed Gerber region or polarity")


def _extrema(start, end, arc):
    yield start
    yield end
    if arc is None:
        return
    i, j, ccw = arc
    cx, cy = start[0]+i, start[1]+j
    r = math.hypot(i, j)
    if r == 0 or abs(math.dist((cx, cy), end)-r) > 2:
        raise ValueError("bad arc radius")
    a, b = math.atan2(-j, -i), math.atan2(end[1]-cy, end[0]-cx)
    if not ccw:
        a, b = b, a
    sweep = (b-a) % math.tau or math.tau
    for k, (x, y) in enumerate(((cx+r, cy), (cx, cy+r), (cx-r, cy), (cx, cy-r))):
        if (k*math.pi/2-a) % math.tau <= sweep:
            yield x, y


def _silk_check(contents, board):
    def layer(suffix):
        data, = [v for k, v in contents.items() if k.upper().endswith("." + suffix)]
        return data

    (w, h), allowed = _silk_source(board)
    corners = [(0, 0), (0, h), (w, h), (w, 0), (0, 0)]
    outline = list(_strokes(layer("GKO"), "BoardOutline"))
    if ([(a, b) for _, a, b, _, _, _ in outline] != list(zip(corners, corners[1:]))
            or any(arc or clear or not width for _, _, _, arc, width, clear in outline)):
        raise ValueError("GKO does not match PCB")
    exceptions, counts = [], Counter()
    for side, label in (("GTO", "Top"), ("GBO", "Bottom")):
        for section, a, b, arc, width, clear in _strokes(layer(side), label+"Silkscreen"):
            counts[f"{side}/{section}"] += 1
            xs, ys = zip(*_extrema(a, b, arc))
            margin = [min(xs), min(ys), w-max(xs), h-max(ys)]
            over = [width/2-v for v in margin]
            if max(over) <= 0:
                continue
            match = allowed.pop(tuple(sorted((a, b))), None)
            if (not match or side != "GTO" or section != "PolygonModel" or arc or clear
                    or match[3] != width or max(over) > 2*_Q
                    or [i for i, excess in enumerate(over) if excess > 0] != [0 if match[0] == "J1" else 1]):
                raise ValueError(f"{side} {section} outside GKO at {a} -> {b}")
            exceptions.append({"ref": match[0], "sku": match[1], "poly": match[2],
                               "overhang_mm": max(over)/_Q, "stroke_mm": width/_Q})
    if not counts["GTO/Text"] or not counts["GTO/PolygonModel"] or allowed:
        raise ValueError("incomplete silkscreen export")
    return {"board_sha256": sha(board), "gko_mm": [w/_Q, h/_Q],
            "strokes": dict(counts), "mating_lips": exceptions}


def gerber(path, reference=None, *, board=None):
    errors, plots = [], {}
    contents = _gerber_members(path, errors)
    unique_current = not errors
    for suffix in ("GTL", "GBL", "GTO", "GKO", "DRL"):
        rows = [(n, b) for n, b in contents.items() if n.upper().endswith("." + suffix)]
        if not rows:
            errors.append("missing "+suffix)
        for name, data in rows:
            draws = len(re.findall(rb"(?:X-?\d+|Y-?\d+)(?:Y-?\d+)?D0?1\*", data))
            plots[name] = {"bytes": len(data), "draws": draws}
            valid = (b"M48" in data and b"M30" in data) if suffix == "DRL" else (
                b"%FS" in data and b"%MO" in data and b"M02*" in data
                and (suffix not in {"GTL", "GBL"} or draws > 0))
            if not valid:
                errors.append(name)
    silk = None
    if board is not None:
        try:
            silk = _silk_check(contents, board)
        except (IndexError, ValueError, TypeError, KeyError, ArithmeticError) as exc:
            errors.append("silkscreen: " + str(exc))
    reused, notices = [], []
    if reference and reference.is_file():
        prior_errors = []
        previous = _gerber_members(reference, prior_errors)
        errors.extend(prior_errors)
        prior_hashes = {hashlib.sha256(v).digest() for v in previous.values()}
        for name, data in contents.items():
            fingerprint = hashlib.sha256(data)
            if fingerprint.digest() not in prior_hashes:
                continue
            if (name == _NOTICE_NAME and len(data) == 94 and fingerprint.hexdigest() == _NOTICE_SHA
                    and previous.get(name) == data and unique_current and not prior_errors):
                notices.append(name)
            else:
                reused.append(name)
        if reused:
            errors.append("member bytes copied from earlier archive")
    return {"ok": not errors, "invalid_or_missing": errors, "layers": plots, "silkscreen": silk,
            "reused_members": len(reused), "reused_design_members": sorted(reused),
            "identical_vendor_notices": notices}


def assets_report(stage, archive):
    inputs = [p for p in stage.rglob("*") if p.suffix in {".epcb2",".esch2",".eprj3",".ecfg",".epan2"}]
    # Git recreates mtimes. R6 replays original call times and exact bytes in sheet_images.
    r6 = (archive / "r6-captures/readback.json").is_file()
    latest = max(p.stat().st_mtime_ns for p in inputs)
    names, stale, reused, unbound, failures, zips = ["panel.png"], [], [], [], [], {}
    previous = archive.parent / "032-goal-mode-production-closure/live-routing"
    for i, (board, pages) in enumerate(PAGE_ALLOCATION.items(), 1):
        source = stage / "pcb" / f"PCB{i}.epcb2"
        for suffix in ("pcb.png", "gerber.zip", "bom.csv", "pick-and-place.csv"):
            name = board + "-" + suffix
            file, baseline = archive / name, previous / board / suffix
            names.append(name)
            if file.exists() and baseline.exists() and sha(file) == sha(baseline):
                reused.append(name)
            if suffix == "gerber.zip" and file.exists():
                zips[board] = gerber(file, baseline, board=source)
            nested = archive / board / suffix
            if nested.is_file() and suffix == "gerber.zip":
                zips[board + "/gerber.zip"] = gerber(nested, baseline, board=source)
            if nested.is_file() and (not file.is_file() or sha(file) != sha(nested)):
                failures.append(board + "/" + suffix + " differs from the flat export")
        names.extend(_sheet_path(archive, board + "-" + title + ".png") for title, _ in pages)
    for name in names:
        file = archive / name
        if not file.is_file() or file.stat().st_size < 128:
            failures.append(name)
            continue
        if name.endswith(("-pcb.png", "panel.png")) and max(png(file)["dimensions"]) < 1600:
            failures.append(name + " under 1600 px")
        if not r6 and file.stat().st_mtime_ns < latest:
            stale.append(name)
        if name == "panel.png":
            sources = [stage / "panel/CareCore-Overlay.epan2"]
        elif "-P" in name and name.endswith(".png"):
            title = name.split("-P", 1)[1][:-4]
            sources = list(stage.glob("sch/*/P" + title + ".esch2"))
        else:
            sources = inputs
        if not source_bound(archive, stage, name, sources):
            unbound.append(name)
    sheets = sheet_images(stage, archive)
    return {"ok": not (failures or stale or reused or unbound) and set(PAGE_ALLOCATION).issubset(zips)
            and all(x["ok"] for x in zips.values()) and sheets["ok"],
            "expected": len(names), "older_than_source": stale, "legacy_identical": reused,
            "uncertified": unbound, "missing_or_conflicting": failures, "sheets": sheets, "gerbers": zips}
