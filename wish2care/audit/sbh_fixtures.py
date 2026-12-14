"""Executable SBH-001..010 regression fixtures.

The fixtures intentionally use the same parsed firmware shape and board fields
as :func:`audit_project`.  They are kept outside the historical EasyEDA file
so the ten defect mechanisms can be exercised deterministically without
modifying the archived v0.3 project.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .firmware_ast import parse_firmware
from .rules_electrical import check_electrical
from .rules_interface_layout import check_interface_layout


def _board(*, components: list[dict[str, Any]] | None = None, nets: list[str] | None = None,
           pads: list[dict[str, Any]] | None = None, keepouts: list[dict[str, Any]] | None = None,
           polygons: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "components": components or [],
        "nets": [{"name": item} for item in (nets or [])],
        "pads": pads or [{"netName": item} for item in (nets or [])],
        "keepouts": keepouts or [],
        "polygons": polygons or [],
    }


def _component(ref: str, catalog_id: str, *, value: str | None = None, pin_nets: dict[str, str] | None = None) -> dict[str, Any]:
    return {"ref": ref, "catalog_id": catalog_id, "value": value or catalog_id, "pin_nets": pin_nets or {}}


def _cases() -> tuple[list[tuple[str, dict[str, Any], str]], list[tuple[str, dict[str, Any], str]]]:
    positive = [
        ("SBH-001", _board(components=[_component("BZ1", "buzzer_2k7_smd", value="BUZZER"), _component("D1", "diode_1n4148w", value="1N4148W")], nets=["BUZZER_GATE"]), "#define PIN_BUZZER_GATE 5\nvoid loop(void){gpio_set_level(PIN_BUZZER_GATE, 1);}"),
        ("SBH-002", _board(nets=["ADC2_SENSE"]), "#define ADC2_CHANNEL_3 3\nvoid setup(void){WiFi.mode(WIFI_STA); esp_now_init();}"),
        ("SBH-003", _board(nets=["EOLR_ADC"]), "const int THRESHOLD_A=0; const int THRESHOLD_B=100; const int THRESHOLD_C=2500;"),
        ("SBH-004", _board(nets=["I2C_SDA", "I2C_SCL"]), "const int I2C_SDA=17; const int I2C_SCL=16; void x(void){unsigned char tx=0; hal_i2c_xfer(0x44, &tx, 1, 0, 0);}"),
        ("SBH-005", _board(components=[_component("U1", "reg_3v3", value="AMS1117-3.3")], nets=["VBAT", "3V3"]), "void setup(void){}"),
        ("SBH-006", _board(nets=["GND"]), "void setup(void){gpio_set_direction(GPIO34, GPIO_MODE_INPUT); gpio_set_pull_mode(GPIO34, GPIO_PULLUP_DISABLE);}"),
        ("SBH-007", _board(components=[_component("Q1", "pmos_ao3401a", pin_nets={"1": "GATE", "2": "VBAT", "3": "VSYS"})], nets=["GATE", "VBAT", "VSYS"]), "#define PIN_GATE 4\nvoid loop(void){gpio_set_level(PIN_GATE, 1);}"),
        ("SBH-008", _board(components=[_component("M1", "motor_interface", value="VIBRATION_MOTOR")], nets=["MOTOR_DRAIN", "VBAT"]), "void setup(void){}"),
        ("SBH-009", _board(components=[_component("D1", "diode_ss14", value="SS14", pin_nets={"1": "VBUS", "2": "VBAT"})], nets=["VBUS", "VBAT"]), "void setup(void){}"),
        ("SBH-010", _board(keepouts=[{"polygon": [(0, 0), (8, 0), (8, 4), (0, 4)]}], polygons=[{"points": [(4, 1), (7, 1), (7, 3), (4, 3)]}]), "void setup(void){}"),
    ]
    negative = [
        ("clean-01", _board(components=[_component("BZ1", "buzzer_2k7_smd", value="BUZZER"), _component("D1", "diode_1n4148w", value="1N4148W")], nets=["BUZZER_GATE"]), "void loop(void){hal_pwm_set_tone_hz(0, 2400);}"),
        ("clean-02", _board(nets=["ADC1_SENSE"]), "#define ADC1_CHANNEL_3 3\nvoid setup(void){WiFi.mode(WIFI_STA); esp_now_init();}"),
        ("clean-03", _board(nets=["EOLR_ADC"]), "const int THRESHOLD_A=0; const int THRESHOLD_B=600; const int THRESHOLD_C=1300; const int THRESHOLD_D=2200;"),
        ("clean-04", _board(components=[_component("R1", "res_4k7_basic", pin_nets={"1": "3V3", "2": "I2C_SDA"}),
                                          _component("R2", "res_4k7_basic", pin_nets={"1": "3V3", "2": "I2C_SCL"})], nets=["I2C_SDA", "I2C_SCL"]), "const int I2C_SDA=17; const int I2C_SCL=16; void x(void){unsigned char tx=0; hal_i2c_xfer(0x44, &tx, 1, 0, 0);}"),
        ("clean-05", _board(components=[_component("U1", "ldo_me6211_3v3")], nets=["VBAT", "3V3"]), "void setup(void){}"),
        ("clean-06", _board(components=[_component("R1", "res_10k_basic", value="10k")], nets=["GPIO34", "GND"]), "void setup(void){gpio_set_direction(GPIO34, GPIO_MODE_INPUT); gpio_set_pull_mode(GPIO34, GPIO_PULLUP_DISABLE);}"),
        ("clean-07", _board(components=[_component("Q1", "pmos_ao3401a", pin_nets={"1": "GATE", "2": "VBAT", "3": "VSYS"})], nets=["GATE", "VBAT", "VSYS"]), "#define PIN_GATE 4\nvoid loop(void){gpio_set_level(PIN_GATE, 0);}"),
        ("clean-08", _board(components=[_component("M1", "motor_interface", value="VIBRATION_MOTOR"), _component("D1", "diode_1n4148w", value="1N4148W")], nets=["MOTOR_DRAIN", "VBAT"]), "void setup(void){}"),
        ("clean-09", _board(components=[_component("D1", "diode_ss14", value="SS14", pin_nets={"1": "VBAT", "2": "VBUS"})], nets=["VBUS", "VBAT"]), "void setup(void){}"),
        ("clean-10", _board(keepouts=[{"polygon": [(0, 0), (8, 0), (8, 4), (0, 4)]}], polygons=[{"points": [(12, 1), (15, 1), (15, 3), (12, 3)]}]), "void setup(void){}"),
    ]
    return positive, negative


def _run_case(root: Path, case: tuple[str, dict[str, Any], str]) -> dict[str, Any]:
    name, board, source = case
    source_path = root / f"{name}.c"
    source_path.write_text(source + "\n", encoding="utf-8")
    firmware = parse_firmware(source_path)
    violations = check_electrical(board, firmware) + check_interface_layout(board, firmware)
    unique: list[dict[str, Any]] = []
    seen: set[str] = set()
    for violation in violations:
        if violation["code"] not in seen:
            seen.add(violation["code"])
            unique.append(violation)
    return {"case": name, "detected": [item["code"] for item in unique], "violations": unique, "source": str(source_path)}


def run_fixture_matrix(root: str | Path | None = None) -> dict[str, Any]:
    tool_root = Path(root or os.environ.get("WISH2CARE_TOOLCHAIN_ROOT", "D:/Wish2Care_Toolchains"))
    fixture_root = tool_root / "tmp" / "024-sbh-fixtures"
    fixture_root.mkdir(parents=True, exist_ok=True)
    positive, negative = _cases()
    positive_results = []
    for case in positive:
        result = _run_case(fixture_root, case)
        expected = case[0]
        result.update({"expected": [expected], "pass": result["detected"] == [expected]})
        positive_results.append(result)
    negative_results = []
    for case in negative:
        result = _run_case(fixture_root, case)
        result.update({"expected": [], "pass": result["detected"] == []})
        negative_results.append(result)
    return {"positive_cases": positive_results, "negative_cases": negative_results,
            "summary": {"positive_pass": sum(item["pass"] for item in positive_results), "negative_pass": sum(item["pass"] for item in negative_results), "total": 20}}


def family_board_dict(board: Any) -> dict[str, Any]:
    """Project a FamilyDesignIR board into the parser-shaped audit input."""
    components = []
    pads = []
    for component in board.components:
        pin_nets: dict[str, str] = {}
        for net in board.nets:
            for pin in net.pins:
                if pin.startswith(component.ref + "."):
                    pin_nets[pin.split(".", 1)[1]] = net.name
                    pads.append({"ref": component.ref, "pin": pin.split(".", 1)[1], "netName": net.name})
        courtyard = [(component.x_mm + x, component.y_mm + y) for x, y in component.courtyard]
        components.append({"ref": component.ref, "catalog_id": component.catalog_id, "value": component.catalog_id, "pin_nets": pin_nets, "courtyard": courtyard})
    return {"components": components, "pads": pads, "nets": [{"name": net.name} for net in board.nets], "keepouts": [{"polygon": item.polygon} for item in board.keepouts], "polygons": []}
