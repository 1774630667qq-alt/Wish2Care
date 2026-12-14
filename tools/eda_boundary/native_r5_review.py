"""Read-only projection of the R5 capture. NEVER an approval or session driver.

This adapter is intentionally pinned to the review's original receipts. Different
inputs need a different capture. R2-only tests keep their separate reader.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import csv
import hashlib
import io
import json
import re

from tools.eda_boundary.native_netlists import compare, decode_netlists, _unique

PROOF = "0a69f1ac9425e5776b52732050dd5c284e4e4dee186804d993a9331a06b010ed"
PAGES = "e1ed50844a726f95f9be17bafd909efb32c5de8189e2aa012cffb9657a9c3f8a"
EXPORT = "b1bb64df7c14a74a21eb3ba0a0c7ce692b0e27efe45db07d7f8aa1398bf1e22c"
MANIFEST = "e7a7ae74a1333aa383cdbc8307cf83745e2e996f8e55cea628209acd8686ef2d"
NAMES = ("CareCore-Hub", "CareSentinel-Wet", "CarePager-Mate")


def need(ok, why):
    if not ok:
        raise ValueError("R5: " + why)


def read(file, expected, *, binary=False):
    need(file.is_file() and file == file.resolve() and file.stat().st_nlink == 1, "unsafe path")
    raw = file.read_bytes()
    need(hashlib.sha256(raw).hexdigest() == expected, "receipt or source changed: " + file.name)
    return raw if binary else json.loads(raw, object_pairs_hook=_unique)


def snapshot(stage, pins):
    need(stage.is_dir() and stage == stage.resolve() and len(pins) == 17, "wrong snapshot")
    paths = list(stage.rglob("*"))
    need(all(p == p.resolve() and not p.is_symlink() for p in paths), "linked source")
    need({p.relative_to(stage).as_posix() for p in paths if p.is_file()} == pins.keys(), "source set")
    for key, digest in pins.items():
        read(stage / key, digest, binary=True)


def positions(raw):
    index = {}
    stream = io.StringIO(raw.decode("utf-16"), newline="")
    table = csv.DictReader(stream, delimiter="\t", strict=True)
    need(table.fieldnames == ["No.", "Quantity", "Comment", "Designator", "Footprint", "Value",
                              "Manufacturer Part", "Manufacturer", "Supplier Part", "Supplier"], "CSV schema")
    for i, row in enumerate(table, 1):
        refs = [k.strip() for k in row["Designator"].split(",")]
        need(None not in row and None not in row.values() and int(row["No."]) == i and
             len(refs) == int(row["Quantity"]) and re.fullmatch("C[0-9]+", row["Supplier Part"]), "BOM row")
        for key in refs:
            need(re.fullmatch("[A-Z]+[0-9]+", key) and key not in index, "BOM duplicate/missing designator")
            index[key] = row["Supplier Part"]
    return index


def status(stage, archive, rows=None, sources=None):
    box = archive / "r5-captures"
    board = read(box / "boards.json", PROOF)
    pages = read(box / "sheets.json", PAGES)
    assets = read(archive / "native-exports.json", EXPORT)
    pins = board["known_initial_normalization"]
    snapshot(stage, pins)
    need(pages["stage"] == pins == assets["source_sha256"] and board["manifest"] == pages["source"]
         == assets["manifest"] == MANIFEST and pages["received"] == EXPORT, "edition")
    need(board["api"] == "4.1.126" and board["release"] is False and board["flashed"] is False
         and board["sch_erc_claim"] is False and assets["review_only"] is True
         and pages["review_only"] is True and pages["status"] == "FAIL", "unsupported scope")
    if rows is not None:
        need(len(rows) == 138 and len(sources) == 4 and all(pins.get(k) == h for k, h in sources.items()),
             "BOM source binding")
    docs = pages["documents"]
    profile = read(next(stage.glob("*.eprj3")), pins[next(stage.glob("*.eprj3")).name])["profile"]
    need(len(docs) == 9 and {s["doc"] for s in docs.values()} == profile["sheets"].keys(), "pages")
    issues = pages["locations"]
    need(len({(x["page"], x["component"]) for x in issues}) == len(issues)
         == pages["unique_attribute_findings"] == 53 and all(x["rule"] == "ATTRMATCHCODE" for x in issues)
         and Counter(x["board"] for x in issues) == pages["warnings_per_schematic"], "schematic warnings")
    for key, doc in docs.items():
        page_id = doc["doc"]
        sheet = profile["sheets"][page_id]
        schema = profile["schematics"][sheet["schematic_uuid"]]
        name = profile["boards"][schema["board"]]["title"]
        item = assets["exports"][doc["file"]]
        source = "sch/" + schema["name"] + "/" + key + ".esch2"
        need(name == doc["board"] == item["board"] and item["native"] is True and item["exitCode"] == 0
             and item["outer_ok"] is True and item["docUUID"] == page_id and sheet["title"] == key
             and item["inputs"] == {source: pins[source]} and doc["strict"] is False
             and item["receipt"] == doc["receipt"] and item["sha256"] == doc["png"]
             and sum(x["page"] == page_id and x["board"] == name for x in issues) == doc["warning_count"],
             "schematic linkage: " + key)
        read(archive / doc["file"], doc["png"], binary=True)

    def call(label, uid):
        item = read(box / (label + ".json"), board["raw"][label])
        data = item["value"]
        need(item["action"] == label and item["exit"] == 0 and item["outer_ok"] is True and item["start"] < item["end"]
             and data["owned"] is True and data["focusRetained"] is True and data["doc"] == uid, "focus: " + label)
        return data["data"]

    schematics, brief, identity, groups = {}, {}, {}, {}
    for i, name in enumerate(NAMES, 1):
        state = board["readback"][name]
        uid = state["pcb_focus"]
        alias = "r5m-b" + str(i) + "-"
        drc, strict, rat = [call(alias + label, uid) for label in ("pcb-drc", "pcb-strict", "ratlines")]
        need(state["sha256"] == pins["pcb/PCB%d.epcb2" % i] and drc["drc"] == state["verbose"] == []
             and strict["strict"] is state["strict"] is True and rat["status"] == state["status"] == "active"
             and rat["valid"] is True and rat["total"] == len(rat["data"]) == state["ratlines"] == 0, "physical DRC")
        s = call("r5m-v2-sch-%d-live" % i, state["sch_focus"])
        p = call("r5m-v2-pcb-%d-live" % i, uid)
        schematics[state["sch_focus"]] = json.loads(s["encoded"])
        groups[i] = json.loads(p["encoded"])
    delta = compare(stage, Path(__file__).resolve().parents[2] / "firmware/care_mesh_pro", groups[3], schematics)
    need(delta == board["firmware_contract"] and set(delta) == set(NAMES), "PCB/SCH/firmware parity")
    pool = {h: parts for h, _, parts in decode_netlists(groups[3])}
    for i, name in enumerate(NAMES, 1):
        row = delta[name]
        uid = row["pcb_uuid"]
        counts = (65, 29, 44)[i-1], (188, 87, 128)[i-1], (24, 9, 20)[i-1]
        need(row["parity"] and row["refs"] == counts[0] and row["physical_endpoints"] == row["drawing_endpoints"] == counts[1]
             and counts[2] == pages["warnings_per_schematic"][name] and uid == board["readback"][name]["pcb_focus"],
             "board census")
        current = pool[row["pcb_sha256"]]
        partial = [q for _, _, q in decode_netlists(groups[i]) if q.keys() == current.keys()]
        need(len(partial) == 1 and partial[0] == current, "ambiguous active board")
        filename = name + "-bom.csv"
        csv_ref = assets["exports"][filename]
        need(csv_ref["board"] == name and csv_ref["docUUID"] == csv_ref["focused_document"] == uid
             and csv_ref["native"] is csv_ref["outer_ok"] is True and csv_ref["format"] == "bom"
             and csv_ref["exitCode"] == 0 and csv_ref["editor"] == board["api"] and csv_ref["inputs"] == pins,
             "unlinked BOM")
        physical = positions(read(archive / filename, csv_ref["sha256"], binary=True))
        need(len(physical) == counts[0] and physical == {ref: c["props"]["Supplier Part"] for ref, c in current.items()},
             "native BOM SKU")
        if rows is not None:
            matches = {r["ref"]: (r["unique_id"], r["device"], r["physical_sku"], r["pcb_uuid"])
                       for r in rows if r["board"] == name}
            need(matches == {ref: (c["props"]["Unique ID"], c["props"]["Device"], physical[ref], uid)
                             for ref, c in current.items()}, "position identity")
        identity[name] = dict(refs=len(current), pcb_uuid=uid, pcb_netlist_sha256=row["pcb_sha256"],
                              csv_sha256=csv_ref["sha256"])
        brief[name] = dict(pcb_strict=True, sch_strict=False, strict=False, pcb_rules={}, pcb_findings=0,
                           rats=0, sch_findings=counts[2], signals=[], parts={}, positions=counts[0],
                           endpoints=counts[1], gpio=row["gpio_headers_verified"], bom_sha256=csv_ref["sha256"])
    snapshot(stage, pins)
    observed = dict(capture="R5", version=board["api"], evidence_sha256=PROOF, pages_sha256=PAGES,
                    exports_sha256=EXPORT, input_files=pins, manifest_sha256=MANIFEST,
                    verified_manufacturing=False, visual="未通过", schematic_findings=len(issues),
                    pcb_findings=0, boards=brief)
    return observed, dict(receipt_sha256=EXPORT, netlist_sha256=PROOF, boards=identity)
