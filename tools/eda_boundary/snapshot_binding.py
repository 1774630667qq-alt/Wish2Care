"""Bind a workbench preview to one source and replay the directed-port certificate.

No editor session, fabrication, BOM or visual-quality status is granted here.
The parent manifest identifies the input of the offline transformation, not a
path to open. The board, panel and saved original descriptor must be unchanged.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import re


def _require(valid, label):
    if not valid:
        raise ValueError(label)


def _pairs(rows):
    result = dict(rows)
    _require(len(result) == len(rows), "duplicate JSON key")
    return result


def _read(path, expected):
    from eda_adapter.family_builder import _guard
    _guard(path)
    _require(path.is_file() and 0 < path.stat().st_size <= 500_000, "missing or invalid certificate")
    payload = path.read_bytes()
    _require(hashlib.sha256(payload).hexdigest() == expected, "certificate hash mismatch")
    return json.loads(payload, object_pairs_hook=_pairs)


def _directed(source, files, manifest):
    from tools.eda_boundary.schematic_certificate import certificate
    from tools.eda_boundary.schematic_roles import direction_report
    from tools.eda_boundary.validate_eprj3_bundle import validate_bundle

    before = manifest.get("before")
    sheets = {k for k in files if k.endswith(".esch2")}
    _require(len(sheets) == 9 and isinstance(before, dict) and before.keys() == files.keys()
             and all(isinstance(h, str) and re.fullmatch("[a-f0-9]{64}", h) for h in before.values())
             and {k for k in files if before[k] != files[k]} == sheets,
             "not a schematic-only port revision")
    _require(all(isinstance(manifest.get(k), str) and re.fullmatch("[a-f0-9]{64}", manifest[k])
                 for k in ("source_manifest", "original_manifest", "original_graph", "graph"))
             and manifest["source_manifest"] != manifest["original_manifest"]
             and manifest.get("directional_symbols_unconfirmed") == 0
             and manifest.get("physical_verified") is False and manifest.get("native_drc") is None,
             "invalid port lineage or unsupported verification claim")
    hashes = manifest.get("checks")
    _require(isinstance(hashes, dict) and set(hashes) == {"moves", "pages", "roles", "bundles"},
             "incomplete port certificate")
    receipts = {key: _read(source.parent / "checks" / (key + ".json"), value)
                for key, value in hashes.items()}
    _require(receipts["bundles"].get("ok") is True and receipts["bundles"] == validate_bundle(source),
             "unmatched document closure")
    moves, pages = receipts["moves"], receipts["pages"]
    _require(set(pages) == sheets and set(moves) == {Path(k).stem for k in sheets},
             "pages or port identities incomplete")
    by_page, issued, totals = {}, set(), Counter()
    for key in sorted(sheets):
        page = Path(key).stem
        proof = pages[key]
        _require((proof["before"], proof["after"]) == (before[key], files[key]),
                 "page not bound to root files")
        edits, targets = proof["edits"], moves[page]
        index = {m["marker"]: m for m in edits["marks"]}
        _require(len(index) == len(edits["marks"]) == len(targets) and index.keys() == targets.keys(),
                 "missing or duplicate marker")
        for role, ids in edits["ids"].items():
            keys = set(ids.values())
            _require(role in ("IN", "OUT") and set(ids) == {"symbol", "part", "device"}
                     and len(keys) == 3 and not keys & issued, "reused or invalid local ID")
            issued.update(keys)
        by_page[page] = {}
        for key_id, rule in targets.items():
            role = rule["kind"]
            _require(role in edits["ids"] and index[key_id]["mode"] == role
                     and index[key_id]["net"] == rule["net"], "port assignment mismatch")
            by_page[page][key_id] = {**rule, **edits["ids"][role]}
            totals[role] += 1

    _require(totals == manifest["changes"] == {"OUT": 40, "IN": 40}
             and len(issued) == manifest["local_id_count"], "unexpected directional inventory")
    graph = certificate(source, verified_ports=by_page)
    _require(graph["graph_sha256"] == manifest["graph"] and graph["totals"] == manifest["counts"]
             and all(graph["totals"][k] == v for k, v in
                     {"devices": 138, "nets": 403, "pins": 515, "ports": 289}.items()),
             "port graph differs from declared family")
    firmware = Path(__file__).resolve().parents[2] / "firmware/care_mesh_pro"
    roles = direction_report(graph, firmware)
    _require(roles == receipts["roles"] and len(roles) == 3 and
             all(not r["unresolved_directional_symbols"] for r in roles.values()),
             "firmware roles or directed symbols changed")



def _verify_board_append(path, number, old_sha, now_sha, proof, selected):
    """Reject even a one-byte change outside the permitted metadata records."""
    from eda_adapter.verified_values import DELTAS
    from tools.eda_boundary.native_records import stream
    from copy import deepcopy

    _require(proof["before"] == old_sha and proof["after"] == now_sha
             and proof["changed"] == len(selected) == DELTAS[number-1]
             and proof["printed_attributes_changed"] == 0 and proof["native_drc"] is None
             and proof["release"] is False and proof["attribute"] == "COMPONENT.attrs.Value",
             "not an isolated Value patch")
    original_bytes = proof["prefix_bytes"]
    raw = path.read_bytes()
    _require(isinstance(original_bytes, int) and 0 < original_bytes < len(raw)
             and hashlib.sha256(raw[:original_bytes]).hexdigest() == old_sha
             and hashlib.sha256(raw[original_bytes:]).hexdigest() == proof["tail_sha256"]
             and raw[original_bytes:].startswith(b"|\n") and raw.endswith(b"|\n"),
             "changed original PCB or unexpected append")
    rows = list(stream(path))
    count = len(selected)
    active = {}
    anchors = {p["component"]: p for p in selected.values()}
    _require(len(anchors) == count and raw[:original_bytes].count(b"\n") == len(rows)-count-1,
             "unexpected PCB framing")
    for h, b in rows[:-count]:
        if h["type"] == "DOCHEAD":
            active.clear()
            owner = b["docType"]
        if h["type"] == "COMPONENT":
            if b is None:
                active.pop(h["id"], None)
            else:
                active[h["id"]] = (h, b)
    start = max(h.get("ticket",0) for h, _ in rows[:-count])+1
    _require(owner == "PCB" and proof["new_tickets"] == [start,start+count-1], "not a PCB delta")
    for n, (h,b) in enumerate(rows[-count:], start):
        key = h["id"]
        old_head, old_body = active[key]
        _require(key in anchors and h == dict(old_head,ticket=n)
                 and "Value" not in old_body["attrs"], "wrong board element")
        pick = anchors.pop(key)
        expected = deepcopy(old_body)
        _require(expected["attrs"]["Unique ID"] == pick["uid"]
                 and expected["attrs"]["Channel ID"] == pick["channel"]
                 and expected["locked"] is True, "wrong locked component")
        expected["attrs"]["Value"] = pick["value"]
        _require(json.dumps(expected, ensure_ascii=False) == json.dumps(b, ensure_ascii=False),
                 "changes beyond hidden Value")
    _require(not anchors, "partial Value coverage")


def _bound_sheet_revision(source, files, manifest):
    from tools.eda_boundary.panel_print_readback import verify_sheet
    from eda_adapter.family_builder import _guard

    _require(manifest["release"] is manifest["native_session"] is manifest["physical_verified"] is False
             and manifest["native_drc"] is None and manifest["format_validated"] is True,
             "production status cannot be inferred")
    hashes = manifest["proof"]
    _require(set(hashes) == {"port","electrical","font","panel","values","face-input"}
             and hashes["port"] == manifest["source_manifest"], "incomplete joined lineage")
    folder = source.parent / "proof"
    port, joined, face, electrical = [
        _read(folder/(k+".json"), hashes[k]) for k in ("port","values","panel","electrical")]
    old = manifest["before"]
    targets = {f"pcb/PCB{n}.epcb2" for n in (1,2,3)}
    panel = "panel/CareCore-Overlay.epan2"
    _require(port["schema"] == "wish2care.port-binding/v1" and
             joined["schema"] == "wish2care.cold-value-only/1" and
             face["schema"] == "wish2care.cold-panel-sheet/1" and
             port["after"] == old == joined["before"] == face["before"] == electrical["frozen_set"]
             and joined["source_manifest"] == face["source_manifest"] == electrical["source"] == hashes["port"]
             and joined["baseline_receipt"] == hashes["electrical"] and
             face["font_receipt"] == hashes["font"] and port["checks"] == manifest["checks"]
             and all(not r["release"] for r in (port, joined, face, electrical))
             and set(files) == set(old) == set(joined["after"]) == set(face["after"])
             and {k for k in files if old[k] != files[k]} == targets | {panel}
             and joined["after"] == {**old, **{k:files[k] for k in targets}}
             and face["after"] == {**old, panel:files[panel]} and hashes["face-input"] == old[panel],
             "not the certified independent 3+1 delta")
    _directed(source, old, port)
    _require(manifest["graph"] == port["graph"] and manifest["counts"] == port["counts"]
             and manifest["entities"] == joined["delta"], "graph lineage differs")
    selected = electrical["dry_comparison"]["selected"]
    for n, name in enumerate(("CareCore-Hub","CareSentinel-Wet","CarePager-Mate"),1):
        k = f"pcb/PCB{n}.epcb2"
        _verify_board_append(source/k, n, old[k], files[k], joined["delta"][k], selected[name])
    original = _guard(folder/"face-input.epan2")
    _require(hashlib.sha256(original.read_bytes()).hexdigest() == old[panel], "different die template")
    result = verify_sheet(original, source/panel, source/"pcb/PCB1.epcb2",
                          _guard(folder/"font.json"), hashes["font"])
    _require(json.loads(json.dumps(result)) == face["delta"], "mismatched captions or registration")
    formats = manifest["cold_validation"]
    _require(set(formats) == {k for k in files if k.endswith((".esch2",".epcb2",".epan2"))}
             and len(formats) == 13 and all(
                 row["sha256"] == files[k] and row["file"] == k and row["outer"] is row["inner"] is True
                 and row["summary"]["error"] == row["summary"]["warning"] == 0
                 for k,row in formats.items()), "incomplete supplied format evidence")


def review_snapshot(source: Path, digest: str) -> dict:
    from eda_adapter.family_builder import _read_source
    files, project = _read_source(source, digest)
    metadata = _read(source.parent / "manifest.json", digest)
    schema = metadata.get("schema")
    _require(source.name == "stage" and metadata.get("native_session") is False
             and metadata["after"] == files and Path(metadata.get("stagingRoot", "")) == source,
             "not a pinned offline stage")
    if schema == "wish2care.bound-value-print/v1":
        try:
            _bound_sheet_revision(source,files,metadata)
        except (KeyError,TypeError,AttributeError,IndexError) as error:
            raise ValueError("invalid board/print certificate") from error
    elif schema == "wish2care.port-binding/v1":
        try:
            _directed(source, files, metadata)
        except (KeyError, TypeError, AttributeError, IndexError) as error:
            raise ValueError("invalid port certificate") from error
    else:
        _require(schema == "wish2care.family-builder/v2", "not a certified family")
    _require(_read_source(source, digest) == (files, project), "source changed during review")
    return {"manifest_sha256": digest, "inputs": files, "project": project,
            "verified_manufacturing": False}
