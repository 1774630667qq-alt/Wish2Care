"""RG-03 verifies the fixed BOM by part identity across all three designs."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256

import pytest

from tools.eda_boundary import bom_evidence as bom
from tools.verify_release_closure import ARTIFACTS, STAGING
from wish2care.families.care_mesh_pro import build_care_mesh_pro


@pytest.fixture(scope="module")
def population():
    rows, _ = bom._rows(build_care_mesh_pro(), STAGING, detailed=True)
    return rows


def test_r6_classes_and_cost_agree_with_the_pinned_library(population):
    snapshot, supplier = bom._r6_snapshot(ARTIFACTS)
    assert len(snapshot["devices"]) == len(supplier) == 37
    assert sum(map(len, snapshot["devices"].values())) == 38
    report = bom._evaluate_r6(population, snapshot, supplier)
    assert report["edition"] == "R6"
    assert report["positions"] == report["supported_source_positions"] == 138
    assert report["catalog_only"] == {"basic": 109, "ratio": 109 / 138}
    assert report["required_ratio"] == 0.77 < report["catalog_only"]["ratio"]
    assert report["embedded_snapshot"] == {bom.BASIC: 109, bom.EXTENDED: 29}
    assert report["extended_count"] == 11 and report["setup_rmb"] == 220
    assert report["plan_extended_limit"] == 9 and not report["plan_limit_met"]
    assert report["extended_quantities"] == {
        "C113952": 1, "C128989": 1, "C146125": 7, "C146126": 3, "C146127": 5,
        "C167321": 2, "C207022": 1, "C255327": 2, "C328062": 3, "C77361": 1, "C82942": 3,
    }
    assert sorted(report["extended_quantities"]) == report["extended_skus"]
    assert Counter(p["board"] for p in population if p["physical_sku"] == "C15127") == {
        "CareCore-Hub": 1, "CarePager-Mate": 1}


def test_all_nine_sheets_reconcile_with_pcb_instances(population):
    evidence = bom._check_schematics(STAGING, population)
    assert len(evidence) == 9
    for relative, digest in evidence.items():
        assert digest == sha256((STAGING / relative).read_bytes()).hexdigest()


@pytest.mark.parametrize("field", ["unique_id", "device", "physical_sku", "footprint_name"])
def test_wrong_board_or_rebound_schematic_identity_rejected(population, field):
    changed = deepcopy(population)
    part = changed[0] if field != "footprint_name" else changed[0]["fields"]
    part[field] = "mismatched"
    with pytest.raises(ValueError, match="schematic/PCB"):
        bom._check_schematics(STAGING, changed)


@pytest.mark.parametrize("fault", ["XH", "empty", "population", "duplicate", "value", "source", "brand",
                                   "alternate", "missing class", "extra class", "LED"])
def test_r6_evidence_fails_closed(population, fault):
    rows = deepcopy(population)
    snapshot, supplier = bom._r6_snapshot(ARTIFACTS)
    mosfet = snapshot["devices"]["C15127"]
    if fault == "XH":
        for row in rows:
            if row["physical_sku"] == "C146125":
                row["catalog"] = row["embedded"] = row["fields"]["JLCPCB Part Class"] = bom.BASIC
    elif fault == "empty":
        next(r for r in rows if r["physical_sku"] == "C15127")["embedded"] = None
    elif fault == "population":
        snapshot["quantities"]["C146125"] -= 1
        snapshot["quantities"]["C146126"] += 1
    elif fault == "duplicate":
        rows[0]["unique_id"] = rows[1]["unique_id"]
    elif fault == "value":
        next(r for r in rows if r["physical_sku"] == "C25803")["fields"]["Value"] = "10kΩ"
    elif fault == "source":
        rows[0]["source_sku"] = "C146125"
    elif fault == "brand":
        supplier["C146125"]["componentBrand"] = "other"
    elif fault == "alternate":
        supplier["C146125"]["componentCode"] = "C146126"
    elif fault == "missing class":
        del mosfet["be56508f80684877b262e15e4d50e175"]
    elif fault == "extra class":
        mosfet["96dbfcb23d59420482fe6fc2a046d110"].update(
            {"Manufacturer Part": "AO3401A", "JLCPCB Part Class": bom.EXTENDED})
    elif fault == "LED":
        supplier["C2290"]["componentModel"] = "KT-0603R"
    with pytest.raises(ValueError):
        bom._evaluate_r6(rows, snapshot, supplier)


@pytest.mark.parametrize("name", ["elib-bom-r6.json", "supplier-properties.json"])
def test_unpinned_product_or_library_snapshot_rejected(tmp_path, name):
    for filename in ("elib-bom-r6.json", "supplier-properties.json"):
        raw = (ARTIFACTS / filename).read_bytes()
        (tmp_path / filename).write_bytes(raw + (b" " if filename == name else b""))
    with pytest.raises(ValueError, match="evidence changed"):
        bom._r6_snapshot(tmp_path)


def test_native_bom_and_placement_cannot_be_rebound(population):
    expected = {r["ref"]: r for r in population if r["board"] == "CareCore-Hub"}
    export = (ARTIFACTS / "CareCore-Hub-bom.csv").read_bytes()
    placement = (ARTIFACTS / "CareCore-Hub-pick-and-place.csv").read_bytes()
    bom._check_tables(export, placement, expected)
    for item, before, after in ((0, "C25803", "C25804"), (0, "100kΩ", "10kΩ"),
                                (0, "R0603", "R0805"), (1, '"C1"', '"C2"'),
                                (1, '"C0805"', '"C0402"'), (1, '"AO3401A_P"', '"AO3400A"'),
                                (1, '"2"', '"20"')):
        pair = [export, placement]
        original = pair[item].decode("utf-16")
        assert before in original
        pair[item] = original.replace(before, after, 1).encode("utf-16")
        with pytest.raises(ValueError):
            bom._check_tables(*pair, expected)


def test_r6_bom_binds_all_six_native_tables_and_nine_sheets():
    result = bom.audit_bom(build_care_mesh_pro(), STAGING, ARTIFACTS)
    assert result["ok"], result
    assert result["edition"] == "R6"
    assert len(result["bundle"]["tables_sha256"]) == 6
    assert len(result["bundle"]["schematics_sha256"]) == 9
    assert result["native_binding"]["receipt_sha256"] == bom._sha(ARTIFACTS / "native-exports.json")
