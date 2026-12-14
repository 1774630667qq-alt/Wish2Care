"""Negative controls for 034 evidence; no editor calls or production writes."""
from __future__ import annotations
import json
from pathlib import Path
import shutil
import struct
from zipfile import ZipFile
import zlib
import pytest

from tools.eda_boundary.release_assets import (gerber, png, strict_bundle, sheet_images,
                                               schematic_report)
from tools.eda_boundary.validate_eprj3_bundle import validate_bundle
from tools.eda_boundary.verify_schematic_geometry import audit_schematics
from tools.verify_release_closure import index_files, fingerprint, ROOT, STAGING, ARTIFACTS
from wish2care.families.care_mesh_pro import build_care_mesh_pro
from eda_adapter.pcb_layout_engine import audit_layout


def test_duplicate_typed_page_cannot_close_uuid_inventory(tmp_path):
    source = next(STAGING.glob("sch/Schematic1/P1*.esch2"))
    target = tmp_path / "sch/Schematic1"
    target.mkdir(parents=True)
    shutil.copy(next(STAGING.glob("*.eprj3")), tmp_path)
    shutil.copy(source, target / source.name)
    shutil.copy(source, target / "duplicate.esch2")
    result = validate_bundle(tmp_path)
    assert not result["ok"] and len(result["duplicate_uuids"]) == 1
    assert len(result["missing_uuids"]) == 15


def test_nine_pages_use_visible_native_net_and_business_parts():
    result = audit_schematics(STAGING)
    assert result["ok"]
    assert [r["logical_endpoints"] for r in result["boards"].values()] == [188, 87, 128]
    assert [len(r["pages"]) for r in result["boards"].values()] == [4, 2, 3]
    assert all(not page["errors"] and len(page["refs"]) >= 8 for r in result["boards"].values()
               for page in r["pages"])


@pytest.mark.parametrize("fault", ["sha", "raw_error", "duplicate_file", "lenient", "exit"])
def test_strict_format_requires_content_identity_and_inner_result(tmp_path, fault):
    p = ARTIFACTS / "strict-format-r6.json"
    doc = json.loads(p.read_bytes())
    row = doc["files"][0]
    if fault == "sha":
        row["after"] = "0"*64
    elif fault == "raw_error":
        row["raw"]["value"]["summary"]["error"] = 1
    elif fault == "duplicate_file":
        doc["files"][-1] = row
    elif fault == "lenient":
        doc["args"][-1] = "true"
    else:
        row["exitCode"] = 1
    (tmp_path / "strict-format-native-r2.json").write_text(json.dumps(doc), encoding="utf-8")
    assert not strict_bundle(STAGING, tmp_path)["ok"]


def test_native_format_distinct_from_drc():
    evidence = strict_bundle(STAGING, ARTIFACTS)
    assert evidence["ok"] and len(evidence["files"]) == 13
    assert "not DRC" in evidence["scope"]


def test_placeholder_zip_members_are_not_draws(tmp_path):
    f = tmp_path / "bad.zip"
    with ZipFile(f, "w") as z:
        for ext in ("GTL", "GBL", "GTO", "GKO", "DRL"):
            z.writestr("CareMesh." + ext, b"G04 D01*\n")
    report = gerber(f)
    assert not report["ok"] and len(report["invalid_or_missing"]) == 5
    assert all(r["draws"] == 0 for r in report["layers"].values())


def test_flat_panel_png_rejected_even_with_good_header(tmp_path):
    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    f = tmp_path/"empty.png"
    f.write_bytes(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR", struct.pack(">IIBBBBB", 40, 40, 8, 2, 0, 0, 0))
                  + chunk(b"IDAT", zlib.compress(bytes(121*40))) + chunk(b"IEND", b""))
    assert png(f, panel=True)["pixel_variance"] == 0
    assert not png(f, panel=True)["ok"]


def test_duplicate_schematic_exports_are_never_unique(tmp_path, r2_capture):
    STAGING, ARTIFACTS = r2_capture
    src = ARTIFACTS / "CareCore-Hub-schematic.png"
    for name in (ARTIFACTS / "native-review-r2").glob("*-P[1234]_*.png"):
        shutil.copyfile(src, tmp_path / name.name)
    report = sheet_images(STAGING, tmp_path)
    assert not report["ok"] and report["files"] == 9 and report["unique_png"] == 1


def test_schematic_parity_not_derived_from_logical_counts():
    report = schematic_report(STAGING, ARTIFACTS, build_care_mesh_pro())
    for row in report["boards"].values():
        if row["endpoints"] != row["actual"]:
            assert row["delta"] and not report["net_parity"] and not report["ok"]


def test_wet_board_screen_checks_units_and_geometry():
    row = audit_layout(STAGING / "pcb/PCB2.epcb2", "PCB2")
    if row["min_spacing_mil"] < 5.9 or not row["checks"]["gnd_span_screen"]:
        assert not row["offline_screen_ok"]
    assert row["native_drc"] is None
    assert row["silk_draft"]["applied_to_pcb"] is False
    assert len(row["silk_draft"]["planned_centers_mm"]) + len(row["silk_draft"]["unplaced"]) == 29


def test_audit_fingerprint_includes_cad_and_firmware():
    original = index_files(ROOT)
    copy = dict(original)
    copy["designs/staging/care_mesh_pro_v2/pcb/PCB1.epcb2"] = "bad"
    assert fingerprint(original) != fingerprint(copy)
    assert "firmware/care_mesh_pro/carecore_hub/src/main.cpp" in original


def test_five_bringup_anchors_are_the_actual_selected_pad_centers():
    from wish2care.workbench import _points
    from wish2care.pcb_projection import project_pcb
    actual = _points([project_pcb(STAGING / "pcb" / f"PCB{i}.epcb2") for i in (1, 2, 3)])
    expected = [point for board in build_care_mesh_pro().boards for point in board.test_points]
    assert len(expected) == 5
    assert [(p["name"], p["net"], p["x"], p["y"]) for p in actual] == [
        (p.name, p.net, p.x_mm, p.y_mm) for p in expected]
