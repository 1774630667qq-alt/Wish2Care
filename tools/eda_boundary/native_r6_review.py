"""Offline verification of the cold 4.1.126 R6 capture and both owned renderers."""
from __future__ import annotations

from datetime import datetime
import hashlib
import json
from pathlib import Path
import struct

from tools.eda_boundary.native_netlists import compare, decode_netlists
from tools.eda_boundary.native_r5_review import NAMES, positions, read, snapshot
from tools.eda_boundary.verify_isolated_staging import unpack_sheets

PROOF = "138e62c07be4f59f15cf5dae9bae77c162226c101272a03323473d3a148edad0"
POST = "c7e48c3f92732ed5dd313a43e1b9c0d69e85ecd8c081c905e5e05314e3e62107"
CLI = "6595d03d5a4416fd7390bb07269384df3151a276d9aa2f345e2babed9f0633f4"


def need(ok, why):
    if not ok:
        raise ValueError("R6: " + why)


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def postflight(archive):
    post = read(archive / "r6-captures/postflight.json", POST)
    need(post["readback_sha256"] == PROOF and post["remaining_cli"] == 0 and len(post["closed"]) == 2
         and all(r["origin"] == "cli" and r["close"]["exit"] == 0 and r["close"]["outer_ok"] is True
                 for r in post["closed"]) and post["registry"]["outer_ok"] is True
         and post["registry"]["exit"] == 0, "session cleanup")
    return post


def status(stage, archive, rows=None, sources=None):
    box = archive / "r6-captures"
    proof = read(box / "readback.json", PROOF)
    post = postflight(archive)
    need(proof["api"] == "4.1.126" and proof["app_sha256"] == CLI and proof["origin"] == "cli"
         and proof["flashed"] is proof["release"] is False
         and post["closed"][0]["session_sha256"] == proof["panel_session_sha256"], "scope")
    pins = proof["sources"]
    snapshot(stage, pins)
    if rows is not None:
        need(len(rows) == 138 and len(sources) == 4 and all(pins.get(k) == h for k, h in sources.items()),
             "BOM sources")
    manifest = _hash(json.dumps(pins, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode())
    assets = read(archive / "native-exports.json", proof["exports_sha256"])
    need(assets["review_only"] is True and pins == assets["source_sha256"]
         and manifest == proof["manifest"] == assets["manifest"], "export inputs")
    read(archive / "strict-format-r6.json", proof["format_sha256"])
    project, = stage.glob("*.eprj3")
    profile = read(project, pins[project.name])["profile"]
    calls, files, projects, schematics, groups = set(), set(), set(), {}, []
    visual = {}

    def call(label, uid, kind):
        prefix = "panel_" if kind == 26 else ""
        r = read(box / (label + ".json"), proof["raw"][label])
        v = r["value"]
        need(r["exit"] == 0 and r["outer_ok"] is True and r["action"] == label
             and r["session_sha256"] == proof[prefix + "session_sha256"]
             and datetime.fromisoformat(proof[prefix + "opened"]) <= datetime.fromisoformat(r["start"])
             < datetime.fromisoformat(r["end"]) < datetime.fromisoformat(post["registry"]["end"])
             and v["doc"] == uid and v["kind"] == kind and v["project"]
             and v["tab"] == uid + "@" + v["project"]
             and v["ready"] is v["consistent"] is v["focusRetained"] is True, "focus " + label)
        calls.add(label)
        projects.add(v["project"])
        return r

    def check_file(name, r, owner, uid, inputs, content=None):
        info = assets["exports"][name]
        raw = read(archive / name, info["sha256"], binary=True)
        v = r["value"]
        need(info["board"] == owner and info["inputs"] == inputs and info["docUUID"] == uid
             and info["receipt"] == proof["raw"][r["action"]] and info["focused_document"] == v["doc"]
             and info["native"] is info["outer_ok"] is True and info["exitCode"] == 0
             and info["editor"] == proof["api"] and info["script"] == r["code_sha256"]
             and r["start"] == info["start"] and r["end"] == info["end"], "provenance " + name)
        if content is None:
            need(v["data"]["size"] == len(raw) and info["sha256"] == v["data"]["sha256"], name)
        else:
            need(content == raw and v["data"]["sha256"] == info["archive_sha256"], name)
        if name.endswith(".png"):
            dims = list(struct.unpack(">II", raw[16:24]))
            need(raw.startswith(b"\x89PNG\r\n\x1a\n") and info["dimensions"] == dims
                 and max(dims) >= (2400 if content else 1600), "image " + name)
            visual[name] = info["sha256"]
        files.add(name)
        return raw

    for i, name in enumerate(NAMES, 1):
        bid, = [k for k, b in profile["boards"].items() if b["title"] == name]
        sch, = [k for k, b in profile["schematics"].items() if b["board"] == bid]
        pcb, = [k for k, b in profile["pcbs"].items() if b["board"] == bid]
        pages = {k: v["title"] for k, v in profile["sheets"].items() if v["schematic_uuid"] == sch}
        first, = [k for k in pages if profile["sheets"][k]["zIndex"] == 1]
        sid, pid = f"s{i}1", f"b{i}"
        schematics[first] = call(sid + "-net", first, 1)["value"]["data"]
        groups.append(call(pid + "-net", pcb, 3)["value"]["data"])
        batch = call(sid + "-png", first, 1)
        zipped = batch["value"]["data"]
        archive_data = read(box / (sid + "-png.zip"), zipped["sha256"], binary=True)
        need(len(archive_data) == zipped["size"], "sheet archive length")
        images = unpack_sheets(archive_data, pages)
        for doc, title in pages.items():
            key = f"s{i}{profile['sheets'][doc]['zIndex']}-drc"
            check = call(key, doc, 1)["value"]["data"]
            file = name + "-" + title + ".png"
            source = f"sch/Schematic{i}/{title}.esch2"
            need(check["strict"] is True and check["drc"] == []
                 and assets["exports"][file]["page_receipt"] == proof["raw"][key], "schematic " + title)
            check_file(file, batch, name, doc, {source: pins[source]}, images[doc])
        d = call(pid + "-drc", pcb, 3)["value"]["data"]
        need(d["strict"] is True and d["drc"] == [] and d["status"] == "active"
             and d["rats"] == {"items": [], "total": 0, "hasMore": False}, "PCB DRC " + name)
        for action, suffix in (("bom", "bom.csv"), ("pnp", "pick-and-place.csv"),
                               ("gerber", "gerber.zip"), ("viewport", "pcb.png")):
            check_file(name + "-" + suffix, call(pid + "-" + action, pcb, 3), name, pcb, pins)

    panel, = profile["panels"]
    rel = "panel/CareCore-Overlay.epan2"
    check_file("panel.png", call("panel-viewport", panel, 26), "CareCore-Overlay", panel, {rel: pins[rel]})
    full = read(box / "substrate.json", proof["substrate_sha256"])
    area = full["value"]["data"]
    need(full["value"]["doc"] == panel and full["value"]["focusRetained"] is True
         and full["session_sha256"] == proof["panel_session_sha256"]
         and len(read(box / "substrate.png", area["sha256"], binary=True)) == area["size"]
         and area["area"]["top"] >= 300 and area["area"]["bottom"] <= 0, "mother sheet")
    need(calls == proof["raw"].keys() and files == assets["exports"].keys() and len(files) == 22
         and len(set(visual.values())) == 13 and len(projects) == 1 and groups[0] == groups[1] == groups[2],
         "capture coverage")
    pool = {h: parts for h, project_id, parts in decode_netlists(groups[0]) if project_id in projects}
    fw = Path(__file__).resolve().parents[2] / "firmware/care_mesh_pro"
    delta = compare(stage, fw, groups[0], schematics)
    need(delta == proof["firmware_contract"] and set(delta) == set(NAMES), "firmware and pin parity")
    brief, identity = {}, {}
    for i, name in enumerate(NAMES):
        row = delta[name]
        uid = row["pcb_uuid"]
        count, ends, gpio = (65, 29, 44)[i], (188, 87, 128)[i], (17, 10, 13)[i]
        need(row["parity"] and row["refs"] == count and not row["endpoint_delta"] and not row["device_delta"]
             and row["physical_endpoints"] == row["drawing_endpoints"] == ends
             and row["gpio_headers_verified"] == gpio, "board census")
        current = pool[row["pcb_sha256"]]
        filename = name + "-bom.csv"
        sku = assets["exports"][filename]["sha256"]
        physical = positions(read(archive / filename, sku, binary=True))
        need(physical == {ref: c["props"]["Supplier Part"] for ref, c in current.items()}, "BOM identity")
        if rows is not None:
            matches = {r["ref"]: (r["unique_id"], r["device"], r["physical_sku"], r["pcb_uuid"])
                       for r in rows if r["board"] == name}
            need(matches == {ref: (c["props"]["Unique ID"], c["props"]["Device"], physical[ref], uid)
                             for ref, c in current.items()}, "position identity")
        identity[name] = dict(refs=count, pcb_uuid=uid, pcb_netlist_sha256=row["pcb_sha256"], csv_sha256=sku)
        brief[name] = dict(pcb_strict=True, sch_strict=True, strict=True, pcb_rules={}, pcb_findings=0,
                           rats=0, sch_findings=0, signals=[], parts={}, positions=count, endpoints=ends,
                           gpio=gpio, bom_sha256=sku)
    snapshot(stage, pins)
    observed = dict(capture="R6", version=proof["api"], evidence_sha256=PROOF,
                    pages_sha256=_hash(json.dumps(visual, sort_keys=True).encode()),
                    exports_sha256=proof["exports_sha256"], input_files=pins, manifest_sha256=manifest,
                    verified_manufacturing=False, visual="工程自检通过", schematic_findings=0,
                    pcb_findings=0, boards=brief)
    return observed, dict(receipt_sha256=proof["exports_sha256"], netlist_sha256=PROOF, boards=identity)

