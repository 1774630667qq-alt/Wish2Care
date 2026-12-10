from __future__ import annotations

import json
from pathlib import Path

import pytest

from wish2care.audit.epcb_parser import parse_epcb2
from wish2care.audit.firmware_ast import parse_firmware
from wish2care.audit.sbh_fixtures import family_board_dict
from wish2care.families.care_mesh_pro import build_care_mesh_pro
from wish2care.harness_verifier import verify_harness, verify_live_harness
from wish2care.ir import validate_ir
from wish2care.sim.mixed_signal_theater import run_theater
from wish2care.workbench import build_workbench
from tools.eda_boundary.validate_eprj3_bundle import validate_bundle


ROOT = Path(__file__).resolve().parents[1]


def test_family_ir_is_zero_error():
    assert validate_ir(build_care_mesh_pro()) == []


@pytest.mark.parametrize("board_name,expected", [("CareCore-Hub", 65), ("CareSentinel-Wet", 29), ("CarePager-Mate", 44)])
def test_family_component_baseline(board_name, expected):
    board = next(item for item in build_care_mesh_pro().boards if item.name == board_name)
    assert len(board.components) == expected


@pytest.mark.parametrize("board_name,expected", [("CareCore-Hub", 41), ("CareSentinel-Wet", 19), ("CarePager-Mate", 32)])
def test_family_net_baseline(board_name, expected):
    board = next(item for item in build_care_mesh_pro().boards if item.name == board_name)
    assert len(board.nets) == expected


@pytest.mark.parametrize("source,expected", [
    ("void f(){hal_i2c_xfer(0x44U,0,0,0,0); unsigned x=0x2C;}", ["0x44"]),
    ("void f(){Wire.beginTransmission(0x40);}", ["0x40"]),
    ("#define I2C_ADDR_SENSOR 0x44\nvoid f(){hal_i2c_xfer(I2C_ADDR_SENSOR,0,0,0,0);}", ["0x44"]),
    ("void f(){unsigned x=0xFF; unsigned y=0xC7;}", []),
])
def test_i2c_address_extraction_is_api_scoped(tmp_path, source, expected):
    path = tmp_path / "fixture.c"
    path.write_text(source, encoding="utf-8")
    assert parse_firmware(path)["i2c_addresses"] == expected


def test_real_epcb2_parser_keeps_component_pin_edges():
    board = parse_epcb2(ROOT / "designs/staging/care_mesh_pro_v2/pcb/PCB1.epcb2")
    assert len(board["components"]) == 65
    assert len(board["pads"]) >= 200
    assert any(component["pin_nets"] for component in board["components"])


@pytest.mark.parametrize("path,expected", [("PCB1.epcb2", 65), ("PCB2.epcb2", 29), ("PCB3.epcb2", 44)])
def test_real_epcb2_component_counts(path, expected):
    board = parse_epcb2(ROOT / "designs/staging/care_mesh_pro_v2/pcb" / path)
    assert len(board["components"]) == expected


def test_harness_contract_is_keyed():
    links = build_care_mesh_pro().harness_links
    assert links[0].pins == ["RS485_A", "RS485_B", "GND"]
    assert links[0].metadata["domain"] == "wired_rs485"
    assert links[1].metadata["physical_cable"] is False


def test_harness_positive_order():
    assert verify_harness(["A", "B", "GND"], ["A", "B", "GND"])["ok"]


def test_harness_rejects_mirror_order():
    assert not verify_harness(["A", "B", "GND"], ["B", "A", "GND"])["ok"]


def test_family_board_projection_has_pin_edges():
    board = build_care_mesh_pro().boards[0]
    projected = family_board_dict(board)
    assert len(projected["components"]) == 65
    assert projected["pads"]


def test_workbench_is_single_file(tmp_path):
    result = build_workbench(tmp_path / "workbench.html")
    html = (tmp_path / "workbench.html").read_text(encoding="utf-8")
    assert result["schema"].endswith("/v3")
    assert result["external_fetches"] == 0
    assert "fetch(" not in html
    assert "__DATA__" in html
    assert "CareCore-Hub" in html


def test_theater_has_fleet_and_waveforms(tmp_path):
    result = run_theater(tmp_path / "trace.json")
    assert result["ok"]
    assert result["fleet"]["ok"]
    assert len(result["fleet"]["frames"]) == 3
    assert result["waveforms"]["eolr_states"]


def test_eprj3_bundle_validator_reports_source_files():
    report = validate_bundle(ROOT / "designs/staging/care_mesh_pro_v2")
    assert report["files"]
    assert report["present_uuid_count"] > 0


@pytest.mark.parametrize("index", range(12))
def test_test_point_contract_is_stable(index):
    points = [point for board in build_care_mesh_pro().boards for point in board.test_points]
    assert points[index % len(points)].expected_voltage


@pytest.mark.parametrize("index", range(8))
def test_board_keepout_contract_is_stable(index):
    boards = build_care_mesh_pro().boards
    assert boards[index % 3].keepouts[0].name == "RF_ANTENNA_KEEP_OUT"


def test_live_harness_report_is_explicitly_false_for_broken_030_netlist(tmp_path):
    root = ROOT / "designs/staging/care_mesh_pro_v2/pcb"
    report = verify_live_harness({"CareCore-Hub": root / "PCB1.epcb2", "CareSentinel-Wet": root / "PCB2.epcb2", "CarePager-Mate": root / "PCB3.epcb2"}, tmp_path / "harness.json")
    assert not report["ok"]
    assert (tmp_path / "harness.json").is_file()

