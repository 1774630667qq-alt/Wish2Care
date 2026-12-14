"""Counterexamples keep the audit honest even if the live design changes."""
from pathlib import Path

import pytest

from wish2care.audit.engine import audit_project
from wish2care.audit.firmware_ast import parse_firmware
from wish2care.audit.rules_electrical import check_electrical
from wish2care.audit.sbh_fixtures import run_fixture_matrix

STAGE = Path("designs/staging/care_mesh_pro_v2")
FW = Path("firmware/care_mesh_pro")


def _pullup(signal, rail="3V3"):
    return {"value": "4.7k", "pin_nets": {"1": rail, "2": signal}}


def _check(tmp_path, parts, code="void poll(void){hal_i2c_xfer(0x44U, 0, 0, 0, 0);}"):
    source = tmp_path / "sensor.c"
    source.write_text(code, encoding="utf-8")
    return check_electrical({"components": parts}, parse_firmware(source))


@pytest.mark.parametrize("parts", [
    [], [_pullup("I2C_SDA")], [_pullup("I2C_SCL")],
    [_pullup("I2C_SDA"), _pullup("I2C_SCL", "GND")],
    [{"value": "10k", "pin_nets": {}}], [_pullup("SDA"), _pullup("I2C_SCL")],
    [_pullup("SDA"), {"value": "100k", "pin_nets": {"1": "VDD", "2": "SCL"}}],
])
def test_single_slave_needs_two_actual_pullups(tmp_path, parts):
    assert any(x["code"] == "SBH-004" for x in _check(tmp_path, parts))


def test_single_slave_multiple_transactions_not_a_collision(tmp_path):
    code = """// hal_i2c_xfer(0x45, tx)
    void f(void){Wire.beginTransmission(0x44); Wire.beginTransmission(0x44);}"""
    assert not _check(tmp_path, [_pullup("SDA"), _pullup("SCL")], code)


def test_two_named_devices_at_one_address_collide(tmp_path):
    code = "#define I2C_ADDR_A 0x44U\n#define I2C_ADDR_B 0x44U\n"
    errors = _check(tmp_path, [_pullup("SDA"), _pullup("SCL")], code)
    assert any("collision" in x["message"] for x in errors)


def test_hal_declaration_is_not_a_transaction(tmp_path):
    assert not _check(tmp_path, [], "bool hal_i2c_xfer(uint8_t address, int tx);")


def test_wrong_sht30_address_strap_is_detected(tmp_path):
    parts = [_pullup("SDA"), _pullup("SCL"),
             {"lcsc_id": "C77361", "ref": "U3", "pin_nets": {"2": "3V3"}}]
    assert any("0x45" in x["message"] for x in _check(tmp_path, parts))
    parts[-1]["pin_nets"]["2"] = "GND"
    assert not _check(tmp_path, parts)


def test_twenty_real_sbh_fixtures(tmp_path):
    result = run_fixture_matrix(tmp_path)
    assert result["summary"] == {"positive_pass": 10, "negative_pass": 10, "total": 20}
    assert all(case["pass"] for key in ("positive_cases", "negative_cases") for case in result[key])


def test_board_scope_disjoint_entries_and_common_hal():
    wet = parse_firmware(FW, target="caresentinel_wet")
    pager = parse_firmware(FW, target="carepager_mate")
    assert wet["i2c_addresses"] == ["0x44"]
    assert pager["i2c_addresses"] == [] and pager["i2c_calls"] == 0
    assert any(Path(s).name == "hal_esp32.c" for s in pager["sources"])
    assert not any("caresentinel_wet" in s for s in pager["sources"])


def test_bundle_reads_all_three_targets():
    result = audit_project(next(STAGE.glob("*.eprj3")), FW)
    assert {b["target"] for b in result["boards"]} == {"carecore_hub", "caresentinel_wet", "carepager_mate"}
    assert {b["parser"]["components"] for b in result["boards"]} == {65, 29, 44}
    assert all(b["parser"]["source_count"] > 3 for b in result["boards"])
    assert result["violations"] == [dict(v, pcb=b["pcb"]) for b in result["boards"] for v in b["violations"]]


def test_empty_board_cannot_report_clean(tmp_path):
    file = tmp_path / "empty.epcb2"
    file.write_text("", encoding="utf-8")
    result = audit_project(file, FW)
    assert result["status"] == "fail" and result["violations"][0]["code"] == "AUDIT-INPUT"
