"""Offline controls: authentic native observations are not release approval."""
from __future__ import annotations

import hashlib
import json
import shutil

import pytest

from tools.eda_boundary.native_netlists import decode_netlists
from tools.eda_boundary.native_review import (_pcb_leaves, _sch_leaves, captured_session,
                                              observed_summary, read_drc)
from tools.eda_boundary.release_assets import sheet_images


def _fixture(folder, ARTIFACTS):
    for name in ("native-visible-r2.json", "native-postflight-r2.json", "native-exports.json",
                 "netlist-delta.json"):
        shutil.copyfile(ARTIFACTS / name, folder / name)
    for name in ("native-checks-r2", "drc"):
        shutil.copytree(ARTIFACTS / name, folder / name)


def _netlist(ref="J1"):
    return json.dumps({"version":"2.0.0", "projectId":"test",
                       "components":{"u1":{"props":{"Designator":ref,"Unique ID":"u1"},
                                          "pinInfoMap":{"1":{"number":"1", "net":"GND"}}}}})


def test_native_raw_replies_accept_single_and_project_wide_shapes():
    a, b, c = (_netlist(r) for r in ("J1","U3","C1"))
    assert decode_netlists(a) == decode_netlists([a])
    assert [list(obj[2]) for obj in decode_netlists([b,a,c])] == [["U3"],["J1"],["C1"]]


@pytest.mark.parametrize("bad", [
    [], [None], ["{}"], [{}], [_netlist(), _netlist()], [_netlist(), "not JSON"],
    _netlist().replace('"number": "1"', '"number": "2"'),
    _netlist().replace('"Unique ID": "u1"', '"Unique ID": "u2"'),
    _netlist().replace('"projectId": "test"', '"projectId": "foo", "projectId": "test"'),
])
def test_native_netlist_rejects_incomplete_duplicate_and_conflicting_data(bad):
    with pytest.raises(ValueError):
        decode_netlists(bad)


def test_actual_drc_branch_counts_are_not_violation_counts():
    payload = [{"count":2,"list":[{"count":2,"list":[
        {"errorType":"NET","ruleName":"AA","globalIndex":"01"},
        {"errorType":"NET","ruleName":"AA","globalIndex":"02"}]}]}]
    assert len(_pcb_leaves(payload)) == 2
    payload[0]["count"] = 1
    with pytest.raises(ValueError, match="branch"):
        _pcb_leaves(payload)


def test_schematic_requires_page_ownership_and_distinct_primitive():
    item = {"sheet":"first","primitiveId":"x"}
    rows = [{"rule":"A", "type":"warn", "primitives":[item]}]
    assert _sch_leaves(rows, {"first"}) == {("A","first","x")}
    with pytest.raises(ValueError):
        _sch_leaves(rows, {"second"})
    rows[0]["primitives"].append(item)
    with pytest.raises(ValueError):
        _sch_leaves(rows, {"first"})


def test_r2_raw_coverage_is_not_r2_strict_acceptance(r2_capture):
    STAGING, ARTIFACTS = r2_capture
    proof, post = captured_session(STAGING, ARTIFACTS)
    assert post["closed"] and post["remaining_sessions"] == post["visible_after"] == 0
    sch = read_drc(STAGING, ARTIFACTS, "SCH_PAGE")
    pcb = read_drc(STAGING, ARTIFACTS, "PCB")
    assert sch["verified"] == 9 and not sch["ok"] and sch["total_findings"] == 53
    assert {n: b["findings"] for n, b in sch["boards"].items()} == {
        "CareCore-Hub":24,"CareSentinel-Wet":9,"CarePager-Mate":20}
    assert pcb["verified"] == 3 and not pcb["ok"] and pcb["total_findings"] == 3
    assert all(b["rules"] == {"Import Changes":1} and b["ratlines"] == 0 and not b["strict"]
               and not b["pours_rebuilt"] for b in pcb["boards"].values())
    assert all(not b["strict"] for b in sch["boards"].values())
    assert proof["panel"]["tab"]["ready"] and not proof["panel"]["saved"]
    obs = observed_summary(STAGING, ARTIFACTS)
    assert sum(len(b["signals"]) for b in obs["boards"].values()) == 5
    assert sum(len(b["parts"]) for b in obs["boards"].values()) == 6


def test_nine_native_png_are_bound_but_out_of_frame(r2_capture):
    STAGING, ARTIFACTS = r2_capture
    report = sheet_images(STAGING, ARTIFACTS)
    assert report["files"] == report["unique_png"] == 9
    assert report["capture_complete"] and not report["ok"] and report["visual_review"] == "FAIL"


@pytest.mark.parametrize("case", ["session", "incomplete", "stale", "raw", "strict", "closure", "dedup"])
def test_no_green_on_stale_fabricated_or_misbound_observations(tmp_path, case, r2_capture):
    STAGING, ARTIFACTS = r2_capture
    _fixture(tmp_path, ARTIFACTS)
    proof_path = tmp_path/"native-visible-r2.json"
    proof = json.loads(proof_path.read_bytes())
    if case == "session":
        proof["binding"]["render_id_match"] = False
    elif case == "incomplete":
        proof["results"].pop(next(iter(proof["results"])))
    elif case == "stale":
        proof["inputs"][next(iter(proof["inputs"]))] = "0"*64
    elif case == "raw":
        doc = next(uid for uid,r in proof["results"].items() if r["kind"] == "SCH_PAGE")
        path = tmp_path/"drc"/(doc+".json")
        path.write_bytes(json.dumps({"doc":doc,"drc":[]}).encode())
        proof["results"][doc]["raw_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        proof["results"][doc]["leaf_count"] = proof["results"][doc]["group_count"] = 0
    elif case == "strict":
        r = next(v for v in proof["results"].values() if v["kind"] == "SCH_PAGE")
        r["strict"] = True
    elif case == "closure":
        post = tmp_path/"native-postflight-r2.json"
        data = json.loads(post.read_bytes())
        data["visible_after"] = 1
        post.write_bytes(json.dumps(data).encode())
    elif case == "dedup":
        del proof["schematic_scopes"]["CareCore-Hub"]["findings"][0]
    proof_path.write_bytes(json.dumps(proof).encode())
    result = read_drc(STAGING, tmp_path, "SCH_PAGE")
    assert not result["ok"] and result.get("failure")
    assert observed_summary(STAGING, tmp_path) is None


def test_mismatched_archive_cannot_reuse_flat_sheets(tmp_path, r2_capture):
    STAGING, ARTIFACTS = r2_capture
    _fixture(tmp_path, ARTIFACTS)
    folder = tmp_path/"native-review-r2"
    folder.mkdir()
    (folder/"CareCore-Hub.zip").write_bytes(b"not a ZIP")
    assert not sheet_images(STAGING, tmp_path)["capture_complete"]
