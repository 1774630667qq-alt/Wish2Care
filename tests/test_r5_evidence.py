"""Keep the pinned R5 observations reproducible across the R6 change of sources."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import struct

import pytest

from tools.eda_boundary import bom_evidence as bom
from tools.eda_boundary import native_r5_review as r5
from tools.eda_boundary.native_review import _sch_leaves, captured_session
from tools.eda_boundary.release_assets import strict_bundle
from tools.verify_release_closure import ARTIFACTS, STAGING
from wish2care.bringup import PROBES
from wish2care.families.care_mesh_pro import build_care_mesh_pro
from wish2care.pcb_projection import project_pcb
from wish2care.workbench import _points

BOARDS = (("CareCore-Hub", 65, 188, 229, 664, 80, (7, 2, 5, 10)),
          ("CareSentinel-Wet", 29, 87, 122, 305, 30, (5, 4)),
          ("CarePager-Mate", 44, 128, 164, 428, 49, (6, 2, 12)))


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


@pytest.fixture(scope="module")
def projections():
    return [project_pcb(STAGING / "pcb" / f"PCB{i}.epcb2") for i in (1, 2, 3)]


@pytest.fixture(scope="module")
def snapshot(r5_receipts):
    data = {key: read(r5_receipts / "snapshot" / f"{key}.json")
            for key in ("board", "plots", "pages", "export-check", "panel")}
    folder = r5_receipts / "snapshot"
    assert sha(folder / "board.json") == data["plots"]["board_audit"] == r5.PROOF
    assert sha(folder / "pages.json") == r5.PAGES
    assert sha(folder / "plots.json") == data["export-check"]["shapes"]
    assert data["board"]["manifest"] == data["plots"]["descriptor"] == data["pages"]["source"] == r5.MANIFEST
    assert data["pages"]["received"] == data["export-check"]["exports"] == r5.EXPORT
    original = data["board"]["known_initial_normalization"]
    assert len(original) == 17 and original == data["plots"]["raw_17"]
    assert original == data["pages"]["stage"] == data["export-check"]["source"]
    assert not data["board"]["release"] and not data["plots"]["release"]
    return data


def receipt(folder, label, digest, doc):
    file = folder / "receipts" / (label + ".json")
    assert sha(file) == digest
    row = read(file)
    assert row["action"] == label and row["exit"] == 0 and row["outer_ok"] is True
    assert row["start"] < row["end"] and row["elapsed_ms"] > 0
    reply = row["value"]
    assert reply["owned"] is True and reply["focusRetained"] is True and reply["doc"] == doc
    return reply["data"]


def test_r2_baseline_cannot_certify_current_sources(r2_capture):
    old_stage, old_native = r2_capture
    assert old_stage.resolve() != STAGING.resolve() and not old_native.is_relative_to(ARTIFACTS)
    assert not (ARTIFACTS / "native-visible-r2.json").exists()
    with pytest.raises(ValueError, match="R2 source changed"):
        captured_session(STAGING, old_native)
    assert not bom.audit_bom(build_care_mesh_pro(), STAGING, old_native)["ok"]


def test_r5_reader_rejects_new_sources_and_receipts(snapshot):
    with pytest.raises(ValueError, match="receipt or source changed"):
        r5.snapshot(STAGING, snapshot["board"]["known_initial_normalization"])
    with pytest.raises(ValueError, match="receipt or source changed"):
        r5.read(ARTIFACTS / "r6-captures/b1-drc.json", snapshot["board"]["raw"]["r5m-b1-pcb-drc"])
    with pytest.raises(ValueError, match="R5:"):
        r5.status(STAGING, ARTIFACTS)


def test_r5_positions_are_preserved_and_xh_override_is_rejected(snapshot):
    rows, sources = bom._rows(build_care_mesh_pro(), STAGING)
    assert len(rows) == 138 and len(sources) == 4
    previous = {(board, ref): entry["sku"] for board, proof in snapshot["plots"]["boards"].items()
                for ref, entry in proof["table"]["entries"].items()}
    assert previous == {(r["board"], r["ref"]): r["physical_sku"] for r in rows}
    actual = bom._evaluate(rows, bom._VENDOR)
    assert not actual["physical_source_mismatches"] and not actual["class_conflicts"]
    assert actual["catalog_only"]["basic"] == actual["xh_only_scenario"]["basic"] == 109
    assert actual["embedded_snapshot"] == {"Basic Part": 109, "Extended Part": 29}
    assert actual["catalog_only"]["ratio"] < actual["required_ratio"] and not actual["ok"]
    # Reproduce the old override on a private copy. No XH can count as Basic.
    for row in rows:
        if row["physical_sku"] in {"C146125", "C146126", "C146127"}:
            row["catalog"] = bom.BASIC
    old = bom._evaluate(rows, bom._VENDOR)
    assert not old["ok"] and len(old["class_conflicts"]) == 15
    assert all(t["public"] == t["embedded"] == bom.EXTENDED for t in old["class_conflicts"])
    assert old["catalog_only"]["basic"] == 124 and old["xh_only_scenario"]["basic"] == 109


def test_export_identity_and_scope(snapshot):
    sources = {p.relative_to(STAGING).as_posix(): sha(p) for p in STAGING.rglob("*") if p.is_file()}
    current = read(ARTIFACTS / "r6-captures/readback.json")
    index = read(ARTIFACTS / "native-exports.json")
    assert current["exports_sha256"] == sha(ARTIFACTS / "native-exports.json") != r5.EXPORT
    assert len(sources) == 17 and sources == current["sources"] == index["source_sha256"]
    assert strict_bundle(STAGING, ARTIFACTS)["ok"]
    assert index["review_only"] and len(index["exports"]) == 22
    assert len({name.casefold() for name in index["exports"]}) == 22
    assert sum(name.endswith(".png") for name in index["exports"]) == 13
    assert len({r["sha256"] for r in index["exports"].values()}) == 22
    for name, item in index["exports"].items():
        assert name == Path(name).name and sha(ARTIFACTS / name) == item["sha256"]
        assert item["inputs"] and all(sources[k] == h for k, h in item["inputs"].items())
        if name.endswith(".png"):
            image = (ARTIFACTS / name).read_bytes()
            assert image[:8] == b"\x89PNG\r\n\x1a\n" and image[12:16] == b"IHDR"
            assert list(struct.unpack(">II", image[16:24])) == item["dimensions"]
            assert max(item["dimensions"]) >= (1600 if name.endswith(("-pcb.png", "panel.png")) else 2400)
    assert not snapshot["panel"]["HD_print"] and not snapshot["panel"]["RG06_literal"]
    assert snapshot["panel"]["viewport"] != sha(ARTIFACTS / "panel.png")
    assert snapshot["panel"]["source"] == sha(STAGING / "panel/CareCore-Overlay.epan2")


@pytest.mark.parametrize("index", [1, 2, 3])
def test_board_actual_routing_and_drilling(index, snapshot, projections, r5_receipts):
    name, refs, terminals, pads, tracks, vias, _ = BOARDS[index-1]
    proj = projections[index-1]
    native = snapshot["board"]
    reading = native["readback"][name]
    board_id = proj["uuid"]
    assert reading["pcb_focus"] == board_id
    source = f"pcb/PCB{index}.epcb2"
    assert reading["sha256"] == native["known_initial_normalization"][source] != sha(STAGING / source)
    assert reading["strict"] is True and reading["verbose"] == [] and reading["ratlines"] == 0
    for kind in ("pcb-strict", "pcb-drc", "ratlines"):
        k = f"r5m-b{index}-{kind}"
        v = receipt(r5_receipts, k, native["raw"][k], board_id)
        assert v["owned"] is True and v["focusRetained"] is True
        if kind == "pcb-strict":
            assert v["strict"] is True
        elif kind == "pcb-drc":
            assert v["doc"] == board_id and v["drc"] == []
        else:
            assert v["doc"] == board_id and v["valid"] is True and v["status"] == "active"
            assert v["total"] == v["expected"] == 0 and v["data"] == []
    net = native["firmware_contract"][name]
    assert net["pcb_uuid"] == board_id and net["parity"] is True
    assert net["refs"] == len(proj["components"]) == refs
    assert net["drawing_endpoints"] == net["physical_endpoints"] == terminals
    assert not net["device_delta"] and not net["endpoint_delta"]
    assert sum(len(part["pads"]) for part in proj["components"]) == pads
    assert len(proj["lines"]) == tracks and len(proj["vias"]) == vias
    assert proj["active_spacing_mil"] >= 6 and proj["min_spacing_mil"] >= 5.9
    assert sorted(p["layer"] for p in proj["fills"]
                  if p["kind"] == "POUR" and p["net"] == "GND") == [1, 2]
    physical = snapshot["plots"]["boards"][name]
    assert physical["sha256"] == reading["sha256"]
    assert physical["table"]["bomQty"] == physical["table"]["PnpRows"] == refs
    assert physical["plots"]["GTL"]["pad_flashes"] == pads
    assert sum(physical["plots"][side]["segments"] for side in ("GTL", "GBL")) == tracks
    drills = physical["drilling"]
    assert drills["via_holes"] == vias and len(drills["four_m3_npth"]) == 4
    assert all(t[2] == 320000 and drills["quantum_mm"] == .00001 for t in drills["four_m3_npth"])
    # Counts refer to historical GTO centreline overhangs. R6 measures the full strokes separately.
    assert len(physical["silkscreen"]["straight_centerline_exceptions_in_quantum"]) == [6, 0, 3][index-1]


def test_each_schematic_warning_counted_once(snapshot, r5_receipts):
    pages = snapshot["pages"]
    warnings = set()
    assert pages["fields"] == {"Name":31, "Value":20, "Manufacturer Part":2}
    assert pages["counts"] == {"BI":75, "IN":40, "OUT":40} and pages["direction_matches"] == 155
    for i, (board, _, _, _, _, _, counts) in enumerate(BOARDS, 1):
        docs = snapshot["export-check"]["each_schematic_view"][board]
        assert len(docs) == len(counts)
        for doc, item in docs.items():
            page_number = int(item["title"].split("_")[0][1:])
            label = f"r5m-b{i}-s{page_number}-fresh-"
            groups = receipt(r5_receipts, label+"drc", item["receipts"]["drc"], doc)
            strict = receipt(r5_receipts, label+"strict", item["receipts"]["strict"], doc)
            leaves = _sch_leaves(groups, docs)
            assert strict is False and len(leaves) == sum(counts)
            assert sum(v[1] == doc for v in leaves) == counts[page_number-1]
            warnings |= leaves
    assert len(warnings) == len(pages["locations"]) == pages["unique_attribute_findings"] == 53
    assert warnings == {(r["rule"], r["page"], r["component"]) for r in pages["locations"]}
    assert Counter(v["board"] for v in pages["locations"]) == pages["warnings_per_schematic"]


def test_physical_land_anchors_against_preexisting_native_measurements(projections, r5_receipts):
    actual = {q["name"]: q for q in _points(projections)}
    assert len(actual) == len(PROBES) == 5
    for index in (1, 2, 3):
        report = read(r5_receipts / f"silk/PCB{index}.json")["details"]["report"]
        assert len(report["markers"]) == [3, 1, 1][index-1]
        for key, marker in report["markers"].items():
            expected, found = PROBES[key], actual[key]
            assert found["board"] == index-1 == expected.board
            assert found["pad_id"] == marker["pad_id"] and found["net"] == marker["net"]
            assert found["pad"] == marker["point"] and marker["layer"] == 3
            assert found["marker_id"] == marker["marker_id"] and marker["stroke_mil"] == 5
            assert not found["dedicated_pad"] and not found["access_verified"]
            x0, y0, x1, y1 = marker["bbox_mm"]
            assert (x0, y0, x1, y1) == expected.bbox
            assert (found["x"], found["y"]) == (round((x0+x1)/2, 4), round((y0+y1)/2, 4))
            assert expected.arc_center == pytest.approx(marker["center_mm"], abs=1e-8)
            assert (expected.radius_mil, expected.start, expected.end) == (
                marker["radius_mil"], marker["start_deg"], marker["end_deg"])
            caption = report["measured"]["probe-caption:"+key]
            assert (caption["sid"], caption["text"]) == (expected.caption_id, expected.caption)
            a, b, c, d = caption["bbox_mm"]
            assert expected.caption_xy == (round((a+c)/2, 4), round((b+d)/2, 4))


@pytest.mark.parametrize("fault", [
    "wrong land", "same-net different ID", "net", "move copper", "resize", "move component",
    "move silk", "missing silk", "wrong legend", "misbound marker", "duplicate land",
])
def test_reject_false_probe_links(projections, fault):
    for target in PROBES.values():
        boards = deepcopy(projections)
        board = boards[target.board]
        part, pad = next((p, q) for p in board["components"] for q in p["pads"]
                         if q["native_id"] == target.land_id)
        marker = next(m for m in board["markers"] if m["id"] == target.arc_id)
        if fault == "wrong land":
            pad["n"] = "999"
        elif fault == "same-net different ID":
            pad["native_id"] = marker["pad_id"] = "different-at-identical-xy"
        elif fault == "net":
            pad["net"] = marker["net"] = "GND"
        elif fault == "move copper":
            pad["world_mil"][1] += .1
        elif fault == "resize":
            pad["h"] += .01
        elif fault == "move component":
            part["x"] += .02
        elif fault == "move silk":
            marker["path"][1] += .01
        elif fault == "missing silk":
            board["markers"].remove(marker)
        elif fault == "wrong legend":
            next(t for t in board["legend"] if t["id"] == target.caption_id)["text"] = "NC"
        elif fault == "misbound marker":
            marker["pad_id"] = "not-a-pad"
        elif fault == "duplicate land":
            part["pads"].append(deepcopy(pad))
        with pytest.raises(ValueError):
            _points(boards)


def test_unmarked_r2_land_is_not_a_new_marker(r2_capture):
    stage, _ = r2_capture
    old = [project_pcb(stage / "pcb" / f"PCB{i}.epcb2") for i in (1, 2, 3)]
    assert not any(p["markers"] for p in old)
    with pytest.raises(ValueError):
        _points(old)
