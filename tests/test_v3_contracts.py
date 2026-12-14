"""M0.1/M0.2 deterministic electrical contract checks."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

import pytest

from wish2care.v3.contracts import (
    ActiveBuzzer,
    ExternalLoadContract,
    LEDCRequest,
    PassiveTransducer,
    PowerCase,
    RADAR_PROFILE_RD_03L_V2,
    audit_ledc_isolation,
    acoustic_qualification,
    historical_v03_trigger,
    power_matrix,
    power_qualification,
    radar_profile,
)


V03_BOARD = Path("designs/care_node_mini/pcb/PCB1.epcb2")
V03_FIRMWARE = Path("firmware/care_node_mini/main/main.c")
ARCHIVE = Path("artifacts/eda_boundary_probe/023-gemini-audit-of-022/audit-evidence.json")


def test_active_buzzer_is_dc_cadence_and_not_passive_sbh001a():
    buzzer = ActiveBuzzer()
    assert buzzer.lcsc_id == "C255327"
    assert buzzer.transducer_kind == "active_dc_cadence"
    assert buzzer.requires_ac_carrier is False
    assert buzzer.validate_drive({"mode": "cadence", "on_ms": 120, "off_ms": 80})["ok"]
    # A DC enable is not an AC-carrier violation for an active part.
    assert buzzer.validate_drive({"mode": "static", "level": 1})["ok"]
    assert buzzer.validate_drive({"on_ms": 30})["ok"]
    assert not buzzer.validate_drive({"on_ms": 29})["ok"]
    assert not buzzer.validate_drive({"off_ms": 0})["ok"]
    sweep = buzzer.validate_drive({"mode": "sweep"})
    assert not sweep["ok"] and sweep["violations"][0]["code"] == "SBH-001B"


def test_passive_buzzer_requires_carrier_and_timer():
    transducer = PassiveTransducer()
    assert transducer.transducer_kind == "passive_ac_pwm"
    assert transducer.requires_exclusive_ledc_timer
    assert transducer.carrier_freq_hz_range == (2000, 4000)
    assert transducer.validate_drive({"mode": "pwm", "carrier": True, "frequency_hz": 2700})["ok"]
    static = transducer.validate_drive({"mode": "static", "carrier": False, "level": 1})
    assert not static["ok"] and static["violations"][0]["code"] == "SBH-001A"
    for hz in (1999, 2000, 4000, 4001, None):
        result = transducer.validate_drive({"mode": "pwm", "carrier": True, "frequency_hz": hz})
        assert result["ok"] == (hz in (2000, 4000))
    for duty in (0, 1000):
        assert not transducer.validate_drive({"carrier": True, "frequency_hz": 2700, "duty_permille": duty})["ok"]


def test_ledc_z3_allocates_and_rejects_conflicting_fixed_timer():
    clean = audit_ledc_isolation([
        LEDCRequest("NIGHT_LIGHT_PWM", timer="LEDC_TIMER_0", frequency_hz=1000),
        LEDCRequest("PASSIVE_ALERT_PWM", frequency_hz=2700, exclusive=True),
    ])
    assert clean["ok"]
    assert clean["solver"] == "z3"
    assert clean["assignment"]["PASSIVE_ALERT_PWM"] != "LEDC_TIMER_0"

    conflict = audit_ledc_isolation([
        LEDCRequest("NIGHT_LIGHT_PWM", timer="LEDC_TIMER_0", frequency_hz=1000),
        LEDCRequest("PASSIVE_ALERT_PWM", timer="LEDC_TIMER_0", frequency_hz=2700, exclusive=True),
    ])
    assert not conflict["ok"]
    assert conflict["solver_status"] == "unsat"
    assert conflict["violations"][0]["code"] == "SBH-001B"


def test_historical_v03_sbh001a_is_real_and_active_alias_is_not_false_positive():
    native = historical_v03_trigger(V03_BOARD, V03_FIRMWARE)
    assert native["ok"] and native["evidence"]["native_lcsc_id"] == "C255327"
    result = historical_v03_trigger(V03_BOARD, V03_FIRMWARE, archive=ARCHIVE)
    assert result["detected"] and result["code"] == "SBH-001A"
    assert result["evidence"]["historical_lcsc_id"] == "C96488"
    assert result["evidence"]["archive_sha256"] == sha256(ARCHIVE.read_bytes()).hexdigest()
    assert not result["evidence"]["identity_matches"]
    assert "outputs->buzzer" in result["evidence"]["static_gpio"]

    active = historical_v03_trigger(
        {"lcsc_id": "C255327", "value": "GSD9605YB-3V2800", "transducer_kind": "active_dc_cadence", "nets": ["BUZZER_SW"]},
        "gpio_set_level(PIN_BUZZER_DRV, 1);",
    )
    assert not active["detected"]

    legacy = historical_v03_trigger(
        {"lcsc_id": "C96488", "value": "GSD9605", "nets": ["BUZZER_SW"]},
        "gpio_set_level(PIN_BUZZER_DRV, 1);",
    )
    assert legacy["detected"] and legacy["code"] == "SBH-001A"
    assert not historical_v03_trigger({"lcsc_id": "C96488"}, "gpio_set_level(PIN_BUZZER_DRV, 0);")["detected"]
    assert historical_v03_trigger({"lcsc_id": "C96488"},
                                   "gpio_set_level(PIN_BUZZER_DRV, 1); tone(PIN_LIGHT, 2700);")["detected"]


def test_radar_profile_is_traceable_and_power_connection_complete():
    profile = RADAR_PROFILE_RD_03L_V2
    assert profile.supply_voltage_v == (3.0, 3.6)
    assert profile.nominal_voltage_v == pytest.approx(3.3)
    assert profile.peak_current_ma >= 200
    assert dict(profile.average_current_ua_by_hz)[1] == pytest.approx(73.322)
    assert {pin[1] for pin in profile.pins} >= {"3V3", "GND", "TX", "RX", "OT2"}
    assert profile.source_url.startswith("https://")
    assert profile.datasheet_url.endswith(".pdf")
    assert json.dumps(radar_profile(), ensure_ascii=False)
    radar = ExternalLoadContract.radar_rd_03l_v2("J5")
    assert radar.requires_controlled_rail
    assert radar.input_voltage_v == profile.supply_voltage_v
    assert radar.connector and radar.connector.ref == "J5"


def test_sbh011_six_matrix_rows_and_threshold_negative_cases():
    rows = power_matrix()
    assert len(rows) == 6
    assert [(row["status"], row["expected"]) for row in rows] == [
        ("FAIL", "FAIL"), ("PASS", "PASS"), ("PASS", "PASS"),
        ("FAIL", "FAIL"), ("FAIL", "FAIL"), ("BLOCKED", "BLOCKED"),
    ]
    assert power_qualification()["ok"]

    r6 = rows[0]
    assert r6["case_id"] == "R6_PCB2_J5_VBAT_5V_RADAR" and r6["code"] == "SBH-011-VOLTAGE-DOMAIN"
    assert r6["j5"] == {"1": "VBAT", "2": "RADAR_RETURN", "3": "RADAR_OUT", "4": "GND"}
    assert r6["effective_voltage_v"] == [3.0, 4.2]
    assert rows[3]["code"] == "SBH-011-LOW-SIDE-BYPASS"
    assert rows[4]["code"] == "SBH-011-BACKFEED"
    assert rows[5]["blocked"] == ["load_voltage_v"]

    current = power_qualification(PowerCase(
        case_id="threshold_current", source_rail="3V3_RADAR_SW", source_voltage_v=(3.1, 3.5),
        load_voltage_v=(3.0, 3.6), available_peak_current_ma=199, startup_current_ma=200,
        supply_controlled=True, load_name="Rd-03L_V2", backfeed_protection_present=True,
    ))
    assert not current["ok"] and current["status"] == "FAIL"
    assert current["code"] == "SBH-011-PEAK-CURRENT"

    blocked = power_qualification({"source_rail": "3V3_RADAR_SW", "available_peak_current_ma": 250, "startup_current_ma": 200})
    assert not blocked["ok"] and blocked["status"] == "BLOCKED"

    bypass = power_qualification({
        "source_rail": "3V3_RADAR_SW", "source_voltage_v": (3.1, 3.5), "load_voltage_v": (3.0, 3.6),
        "available_peak_current_ma": 250, "startup_current_ma": 200, "supply_controlled": True,
        "return_net": "RADAR_RETURN", "harness_return_net": "GND", "load_name": "Rd-03L_V2",
        "backfeed_protection_present": True,
    })
    assert not bypass["ok"] and bypass["code"] == "SBH-011-LOW-SIDE-BYPASS"


def test_switch_and_path_loss_at_both_rail_extremes_and_startup_threshold():
    case = PowerCase(source_rail="3V3_RADAR_SW", source_voltage_v=(3.2, 3.65),
                     path_drop_v=(0.02, 0.1), switch_drop_v=(0.03, 0.1),
                     load=ExternalLoadContract.radar_rd_03l_v2(), available_peak_current_ma=200,
                     supply_controlled=True, return_net="RADAR_RETURN")
    result = power_qualification(case)
    assert result["ok"] and result["effective_voltage_v"] == [3.0, 3.6]
    assert power_qualification(case, path_drop_v=(0.02, 0.101))["code"] == "SBH-011-VOLTAGE-DOMAIN"
    assert power_qualification(case, switch_drop_v=(0.029, 0.1))["code"] == "SBH-011-VOLTAGE-DOMAIN"
    assert power_qualification(case, available_peak_current_ma=199)["code"] == "SBH-011-PEAK-CURRENT"
    assert power_qualification(case, supply_controlled=False)["code"] == "SBH-011-CONTROLLED-RAIL"
    assert power_qualification(case, backfeed_protection_present=False)["code"] == "SBH-011-BACKFEED"
    assert power_qualification(case, source_voltage_v=(3.3, 3.0))["status"] == "BLOCKED"


def test_vbus_cannot_imply_valid_presence_when_power_is_lost():
    case = PowerCase(source_rail="VBUS", source_voltage_v=(4.75, 5.25), load_voltage_v=(4.5, 5.5),
                     available_peak_current_ma=300, startup_current_ma=300, backfeed_protection_present=True)
    assert power_qualification(case)["status"] == "BLOCKED"
    assert power_qualification(case, power_loss_behavior="vacant")["status"] == "FAIL"
    assert power_qualification(case, power_loss_behavior="offline_invalid")["ok"]


def test_ledc_cannot_allocate_an_out_of_pool_or_shared_passive_timer():
    lamp = LEDCRequest("LIGHT", "LEDC_TIMER_0", 2700)
    passive = LEDCRequest("ALERT", frequency_hz=2700, transducer_kind="passive_ac_pwm")
    assert audit_ledc_isolation([lamp, passive], ["LEDC_TIMER_0"])["solver_status"] == "unsat"
    assert audit_ledc_isolation([lamp], ["LEDC_TIMER_1"])["solver_status"] == "unsat"
    assert audit_ledc_isolation([lamp, LEDCRequest("GUIDE", lamp.timer, 2700)])["ok"]


def test_qualification_reports_are_json_safe():
    reports = [acoustic_qualification(), power_qualification()]
    assert all(report["ok"] for report in reports)
    assert json.loads(json.dumps(reports, allow_nan=False))[0]["checks"]["native_v03"]["ok"]
