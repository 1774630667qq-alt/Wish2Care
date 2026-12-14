"""RG-03 distrusts title strings, fee exceptions and catalogue-only percentages."""
from copy import deepcopy

import pytest

from tools.eda_boundary import bom_evidence as bom
from tools.verify_release_closure import unified
from tools.eda_boundary.native_review import captured_session
from wish2care.families.care_mesh_pro import build_care_mesh_pro


@pytest.fixture(scope="module")
def capture(r2_capture):
    STAGING, ARTIFACTS = r2_capture
    rows, sources = bom._rows(build_care_mesh_pro(), STAGING)
    evidence, _ = captured_session(STAGING, ARTIFACTS)
    assert len(sources) == 4
    assert all(evidence["inputs"].get(path) == digest for path, digest in sources.items())
    return rows


def test_r2_bom_has_independently_bound_counts(capture):
    result = bom._evaluate(capture, bom._VENDOR)
    assert not result["ok"]
    assert result["catalog_only"] == {"basic": 109, "ratio": 109 / 138}
    assert result["xh_only_scenario"]["basic"] == 109
    assert result["xh_only_scenario"]["ratio"] == 109 / 138 < 0.898
    assert result["embedded_snapshot"] == {"Basic Part": 107, "Extended Part": 29, "unclassified": 2}
    xh = [p for p in capture if p["physical_sku"] in {"C146125", "C146126", "C146127"}]
    assert not result["class_conflicts"] and len(xh) == 15
    assert all(p["catalog"] == p["embedded"] == bom.EXTENDED for p in xh)
    assert {p["physical_sku"] for p in capture if p["embedded"] is None} == {"C15127"}
    assert len(result["physical_source_mismatches"]) == 6
    assert {(p["physical_sku"], p["expected_sku"]) for p in result["physical_source_mismatches"]} == {
        ("C25804", "C25803")}
    assert not result["missing_class_evidence"]
    assert not result["ambiguous_skus"]


def test_historical_basic_override_is_still_detected(capture):
    rows = deepcopy(capture)
    for row in rows:
        if row["physical_sku"] in {"C146125", "C146126", "C146127"}:
            row["catalog"] = bom.BASIC
    result = bom._evaluate(rows, bom._VENDOR)
    assert not result["ok"]
    assert result["catalog_only"] == {"basic": 124, "ratio": 124 / 138}
    assert len(result["class_conflicts"]) == 15
    assert {p["physical_sku"] for p in result["class_conflicts"]} == {"C146125", "C146126", "C146127"}
    assert all(p["public"] == p["embedded"] == bom.EXTENDED for p in result["class_conflicts"])


def test_gate_cannot_pass_on_catalogue_alone(r2_capture):
    stage, archive = r2_capture
    result = unified(build_care_mesh_pro(), stage=stage, archive=archive)
    assert not result["ok"] and result["catalog_basic"] == 109
    assert not result["bom_evidence"]["ok"]
    assert result["bom_evidence"]["identity_sha256"]
    assert len(result["bom_evidence"]["physical_source_mismatches"]) == 6
    assert result["bom_evidence"]["embedded_snapshot"]["unclassified"] == 2


def test_classification_ambiguous_even_if_declared_basic(capture):
    rows = deepcopy(capture)
    next(p for p in rows if p["physical_sku"] == "C146125")["embedded"] = bom.BASIC
    bad = bom._evaluate(rows, bom._VENDOR)
    assert not bad["ok"] and "C146125" in bad["ambiguous_skus"]


def test_unknown_class_has_no_fallback_to_catalogue(capture):
    rows = deepcopy(capture)
    part = next(p for p in rows if p["physical_sku"] not in bom._VENDOR and p["catalog"] == bom.BASIC)
    part["embedded"] = None
    result = bom._evaluate(rows, bom._VENDOR)
    assert not result["ok"] and len(result["missing_class_evidence"]) == 1
    assert result["missing_class_evidence"][0]["ref"] == part["ref"]


def test_vendor_evidence_required_and_sku_bound(capture):
    incomplete = dict(bom._VENDOR)
    del incomplete["C146127"]
    with pytest.raises(ValueError, match="vendor evidence"):
        bom._evaluate(capture, incomplete)
    swapped = {**bom._VENDOR, "C146126": bom._VENDOR["C146125"]}
    with pytest.raises(ValueError, match="vendor evidence"):
        bom._evaluate(capture, swapped)


@pytest.mark.parametrize("key", ["ref", "unique_id"])
def test_duplicated_identity_rejected(capture, key):
    rows = deepcopy(capture)
    rows[0][key] = rows[1][key]
    with pytest.raises(ValueError, match="duplicate"):
        bom._evaluate(rows, bom._VENDOR)


def test_no_offer_or_discount_reclassifies_a_device(capture):
    rows = deepcopy(capture)
    rows[0]["embedded"] = "Promotional Extended"
    with pytest.raises(ValueError, match="noncanonical"):
        bom._evaluate(rows, bom._VENDOR)


def test_unreadable_project_fails_closed(tmp_path):
    result = bom.audit_bom(build_care_mesh_pro(), tmp_path)
    assert not result["ok"] and result["failure"]


@pytest.mark.parametrize("n,accepted", [(123, False), (124, True)])
def test_integer_threshold_without_display_rounding(capture, n, accepted):
    # A synthetic, conflict-free data set exercises the arithmetic in isolation.
    rows = deepcopy(capture)
    for i, row in enumerate(rows):
        sku = f"C9000{i}"
        row.update(physical_sku=sku, source_sku=sku)
        row["embedded"] = row["catalog"] = bom.BASIC if i < n else bom.EXTENDED
    assert bom._evaluate(rows, bom._VENDOR)["ok"] is accepted


def test_independent_evidence_cannot_be_missing_or_rebound(capture, tmp_path, r2_capture):
    STAGING, ARTIFACTS = r2_capture
    import json
    from shutil import copyfile

    family = build_care_mesh_pro()
    for name in ("native-visible-r2.json", "native-postflight-r2.json", "netlist-delta.json",
                 "native-checks-r2/focused-page.json", "native-checks-r2/project-binding.json"):
        target = tmp_path / name
        target.parent.mkdir(exist_ok=True)
        copyfile(ARTIFACTS / name, target)
    assert "failure" in bom.audit_bom(family, STAGING, tmp_path)
    file = "native-bom-identity-r2.json"
    raw = json.loads((ARTIFACTS / file).read_bytes())
    positions = raw["boards"]["CareCore-Hub"]["positions"]
    positions["J2"][1] = positions["J3"][1]
    (tmp_path / file).write_text(json.dumps(raw), encoding="utf-8")
    result = bom.audit_bom(family, STAGING, tmp_path)
    assert not result["ok"] and "identity changed" in result["failure"]
