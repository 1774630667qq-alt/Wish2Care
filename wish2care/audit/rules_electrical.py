from __future__ import annotations
from typing import Any
from ..catalog import CATALOG


def check_electrical(board: dict[str, Any], firmware: dict[str, Any]) -> list[dict[str, Any]]:
    violations = []
    text = firmware.get("text", "")
    buzzer_present = any(item.get("lcsc_id") == "C255327" or "GSD9605" in str(item.get("attrs", {}).get("DeviceName", "")) or "C255327" in str(item) or "BUZZER" in str(item) for item in board.get("components", []))
    if (buzzer_present or any(item.get("netName") in {"BUZZER", "BUZZER_DRV"} for item in board.get("pads", []))) and "gpio_set_level" in text and not firmware.get("pwm"):
        violations.append({"code": "SBH-001", "message": "Passive buzzer is driven by DC GPIO without PWM"})
    if firmware.get("wifi") and firmware.get("adc2_channels"):
        violations.append({"code": "SBH-002", "message": "ADC2 is used while Wi-Fi is enabled"})
    if any(item.get("netName") == "ADC2" for item in board.get("pads", [])) and firmware.get("wifi"):
        violations.append({"code": "SBH-002", "message": "ADC2 net conflicts with Wi-Fi"})
    for value in firmware.get("adc_values_mv", []):
        if value > 2450:
            violations.append({"code": "SBH-003", "message": f"ADC1 value {value}mV exceeds 2.45V window"})
    unsafe_ldo = any(item.get("lcsc_id") in {"C6186"} or "AMS1117" in str(item) or "reg_3v3" in str(item) for item in board.get("components", []))
    unsafe_ldo = unsafe_ldo or any(float(item.get("v_dropout_mv", 0)) > 500 for item in board.get("components", []))
    if firmware.get("single_cell") and unsafe_ldo:
        violations.append({"code": "SBH-004", "message": "AMS1117 dropout is unsafe for a single lithium cell"})
    for write in firmware.get("gpio_writes", []):
        if write.get("gpio") in {0, 2, 4, 5, 12, 15} and write.get("during_boot", True):
            violations.append({"code": "SBH-005", "message": f"GPIO{write['gpio']} is an ESP32 strapping pin"})
    for pin in firmware.get("floating_input_pins", []):
        if pin in {34, 35, 36, 39}:
            violations.append({"code": "SBH-006", "message": f"GPIO{pin} input has no external pull resistor"})
    for pin_name, config in firmware.get("gpio_config", {}).items():
        pin = config.get("gpio", pin_name)
        if isinstance(pin, int) and pin in {34, 35, 36, 39} and "PULLUP_DISABLE" in str(config.get("pull", "")) and config.get("external_pull") is not True:
            violations.append({"code": "SBH-006", "message": f"GPIO{pin} input has no external pull resistor"})
    if firmware.get("polarity_mismatch"):
        violations.append({"code": "SBH-007", "message": "Firmware active polarity disagrees with hardware"})
    if firmware.get("missing_flyback") or firmware.get("ss14_reversed"):
        violations.append({"code": "SBH-008", "message": "Inductive load protection diode is missing or reversed"})
    i2c_devices = firmware.get("i2c_devices", [])
    addresses = [str(item.get("address", item)) if isinstance(item, dict) else str(item) for item in i2c_devices] or firmware.get("i2c_addresses", [])
    pullup = firmware.get("i2c_pullup_ohm", firmware.get("i2c_pullups_ohm"))
    if len(addresses) != len(set(addresses)) or (pullup is not None and ((isinstance(pullup, (int, float)) and pullup < 1100) or pullup is None)):
        violations.append({"code": "SBH-009", "message": "I2C address collision or excessive pull-up current"})
    if firmware.get("antenna_keepout_intrusion") or firmware.get("harness_short"):
        violations.append({"code": "SBH-010", "message": "Antenna keepout or cross-board harness clearance violated"})
    return violations
