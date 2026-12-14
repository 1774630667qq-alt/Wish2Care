"""An optional workbench preview must not mix or overwrite source snapshots."""

from hashlib import sha256
import json
import sys

import pytest

from eda_adapter import family_builder
from wish2care import cli, workbench


@pytest.fixture
def pinned(tmp_path, monkeypatch):
    monkeypatch.setattr(family_builder, "ROOT", tmp_path)
    stage = tmp_path / "frozen" / "stage"
    inputs = {}
    for rel in sorted(family_builder._standard_names() | {"Test.eprj3"}):
        path = stage/rel
        path.parent.mkdir(parents=True,exist_ok=True)
        raw = rel.encode()
        path.write_bytes(raw)
        inputs[rel] = sha256(raw).hexdigest()
    assert len(inputs) == 17
    manifest = {"release":False, "after":inputs, "schema":"wish2care.family-builder/v2",
                "native_session":False, "stagingRoot":str(stage)}
    def seal(row):
        raw = json.dumps(row).encode()
        (stage.parent/"manifest.json").write_bytes(raw)
        return sha256(raw).hexdigest()
    return stage,manifest,seal,seal(manifest)


def test_bound_input_exposes_no_project_path_and_no_release(pinned):
    stage, manifest, _, digest = pinned
    result = workbench._review_input(stage,digest)
    assert result == {"verified_manufacturing":False, "manifest_sha256":digest,
                      "inputs":manifest["after"], "project":"Test.eprj3"}
    assert str(stage) not in json.dumps(result)
    (stage/"pcb/PCB2.epcb2").write_bytes(b"replacement")
    with pytest.raises(ValueError, match="source bytes changed"):
        workbench._review_input(stage,digest)


@pytest.mark.parametrize("field,val", [
    ("native_session",True), ("schema","some-other-program"), ("stagingRoot","D:/wrong/stage"),
    ("release",True),
])
def test_another_family_or_live_proof_is_not_an_input(pinned,field,val):
    stage,report,seal,_=pinned
    digest=seal({**report,field:val})
    with pytest.raises(ValueError):
        workbench._review_input(stage,digest)


def test_snapshot_and_firmware_trace_cannot_be_overwritten(pinned,tmp_path):
    stage,_,_,digest=pinned
    good=tmp_path/"review"/"workbench.html"
    assert workbench._review_destination(stage,good)==good.parent
    assert not good.parent.exists()
    for output in (stage/"workbench.html",stage.parent/"side"/"workbench.html",
                   tmp_path/"workbench.html",good.with_suffix(".json")):
        with pytest.raises(ValueError):
            workbench.build_workbench(output,source=stage,source_sha256=digest)
        assert not output.exists()
    good.parent.mkdir()
    marker=good.parent/"theater-trace.json"
    marker.write_bytes(b"keep")
    with pytest.raises(ValueError):
        workbench.build_workbench(good,source=stage,source_sha256=digest)
    assert marker.read_bytes()==b"keep" and not good.exists()


@pytest.mark.parametrize("opts",[
    {"source":"somewhere"}, {"source_sha256":"f"*64},
    {"source":"somewhere","source_sha256":"f"*64,"pcb":"PCB2.epcb2"},
])
def test_no_ambiguous_fallback_for_half_a_binding(tmp_path,opts):
    out=tmp_path/"unused"/"preview.html"
    with pytest.raises(ValueError,match="together"):
        workbench.build_workbench(out,**opts)
    assert not out.parent.exists()


def test_cli_passes_snapshot_pair_without_single_board_override(tmp_path,monkeypatch):
    got={}
    def fake(output,**kwargs):
        got.update(output=output,**kwargs)
        return {"output":str(output)}
    monkeypatch.setattr(cli,"build_workbench",fake)
    out=tmp_path/"review"/"workbench.html"
    stage=tmp_path/"source"/"stage"
    args=["wish2care","build-workbench","-o",str(out),"--source",str(stage)]
    monkeypatch.setattr(sys,"argv",args)
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code==2 and not got
    monkeypatch.setattr(sys,"argv",args+["--source-sha256","c"*64])
    assert cli.main()==0
    assert got==dict(output=out,pcb=None,source=stage,source_sha256="c"*64)


def direction_fixture(pinned):
    stage, manifest, seal, _ = pinned
    before = {name: ("4"*64 if name.endswith(".esch2") else digest)
              for name, digest in manifest["after"].items()}
    manifest.update(schema="wish2care.port-binding/v1", before=before,
                    original_manifest="1"*64, source_manifest="2"*64,
                    original_graph="3"*64, graph="4"*64,
                    physical_verified=False, native_drc=None, directional_symbols_unconfirmed=0)
    return stage, manifest, seal


def test_port_receipt_cannot_take_credit_for_a_replaced_board(pinned):
    stage, meta, seal = direction_fixture(pinned)
    meta["before"]["pcb/PCB2.epcb2"] = "0"*64
    with pytest.raises(ValueError, match="schematic-only"):
        workbench._review_input(stage, seal(meta))


@pytest.mark.parametrize("field, value", [
    ("original_graph", ""), ("physical_verified", True), ("native_drc", True),
    ("directional_symbols_unconfirmed", 1), ("source_manifest", "1"*64),
])
def test_empty_port_lineage_or_release_claim_is_not_a_review(pinned, field, value):
    stage, meta, seal = direction_fixture(pinned)
    meta[field] = value
    with pytest.raises(ValueError, match="verification claim"):
        workbench._review_input(stage, seal(meta))


def test_port_snapshot_requires_checks_and_rejects_check_tampering(pinned):
    stage, meta, seal = direction_fixture(pinned)
    with pytest.raises(ValueError, match="incomplete port"):
        workbench._review_input(stage, seal(meta))
    meta["checks"] = {k: sha256(b"{}").hexdigest() for k in ("bundles","pages","roles","moves")}
    path = stage.parent / "checks"
    path.mkdir()
    for k in meta["checks"]:
        (path/(k+".json")).write_bytes(b"{}")
    (path/"pages.json").write_bytes(b'{"new":1}')
    with pytest.raises(ValueError, match="certificate hash"):
        workbench._review_input(stage, seal(meta))


def test_duplicate_snapshot_fields_are_not_last_value_wins(pinned):
    stage, meta, _, _ = pinned
    changed = b'{"release":true,' + json.dumps(meta).encode()[1:]
    (stage.parent/"manifest.json").write_bytes(changed)
    with pytest.raises(ValueError, match="duplicate JSON key"):
        workbench._review_input(stage, sha256(changed).hexdigest())


@pytest.fixture
def workbench_r6_contract(pinned):
    """Exercise the view contract on temporary fixture bytes, never as native proof."""
    stage, manifest, _, _ = pinned
    names = {"CareCore-Hub": (65, 188, 17), "CareSentinel-Wet": (29, 87, 10),
             "CarePager-Mate": (44, 128, 13)}
    boards = {name: dict(positions=parts, endpoints=pins, gpio=gpio, rats=0,
                         sch_findings=0, pcb_findings=0, pcb_strict=True, sch_strict=True)
              for name, (parts, pins, gpio) in names.items()}
    native = dict(capture="R6", input_files=manifest["after"], exports_sha256="1" * 64,
                  evidence_sha256="2" * 64, verified_manufacturing=False, boards=boards,
                  schematic_findings=0, pcb_findings=0)
    quote = workbench.optimize_smt_boards(
        [{"components": [vars(c) for c in b.components]} for b in workbench.build_care_mesh_pro().boards])
    bill = dict(edition="R6", ok=True, positions=138, required_ratio=0.77,
                native_binding=dict(receipt_sha256=native["exports_sha256"],
                                    netlist_sha256=native["evidence_sha256"]),
                setup_rmb=220, identity_sha256="3" * 64, class_conflicts=[],
                physical_source_mismatches=[], extended_skus=quote["extended_parts"][:],
                extended_count=11, catalog_only=dict(basic=109, ratio=109 / 138),
                embedded_snapshot={"Basic Part": 109, "Extended Part": 29},
                plan_extended_limit=9, plan_limit_met=False)
    return stage, native, bill, quote


def test_workbench_r6_binding_uses_real_quote_and_discloses_limit(workbench_r6_contract):
    stage, native, bill, quote = workbench_r6_contract
    workbench._bind_edition(stage, native, bill, quote)
    projection = workbench._bom_projection(bill)
    assert projection["native_binding"] == native["exports_sha256"]
    assert projection["plan_limit_met"] is False
    assert projection["plan_extended_limit"] == 9
    assert projection["extended_count"] == quote["unique_extended_count"] == 11
    assert projection["setup_rmb"] == quote["setup_rmb"] == 220


@pytest.mark.parametrize("field, bad", [
    ("capture", "R5"), ("verified_manufacturing", True), ("input_files", {}),
    ("exports_sha256", "a" * 64), ("evidence_sha256", "f" * 64),
    ("schematic_findings", 1), ("pcb_findings", 1),
])
def test_workbench_blocks_unbound_or_failed_capture(workbench_r6_contract, field, bad):
    stage, native, bill, quote = workbench_r6_contract
    with pytest.raises(ValueError):
        workbench._bind_edition(stage, {**native, field: bad}, bill, quote)


@pytest.mark.parametrize("field, bad", [
    ("rats", 1), ("sch_strict", False), ("pcb_strict", "true"), ("positions", 64),
    ("endpoints", 187), ("gpio", 16), ("sch_findings", 1), ("pcb_findings", 1),
])
def test_workbench_rejects_per_board_drift(workbench_r6_contract, field, bad):
    stage, native, bill, quote = workbench_r6_contract
    native["boards"]["CareCore-Hub"][field] = bad
    with pytest.raises(ValueError, match="strict checks incomplete"):
        workbench._bind_edition(stage, native, bill, quote)


@pytest.mark.parametrize("field, bad", [
    ("edition", "R5"), ("setup_rmb", 180), ("extended_skus", []), ("extended_count", 9),
    ("embedded_snapshot", {"Basic Part": 107, "Extended Part": 29, "unclassified": 2}),
    ("class_conflicts", ["C146125"]), ("physical_source_mismatches", ["C15127"]),
])
def test_workbench_rejects_misclassified_bom(workbench_r6_contract, field, bad):
    stage, native, bill, quote = workbench_r6_contract
    with pytest.raises(ValueError):
        workbench._bind_edition(stage, native, {**bill, field: bad}, quote)
