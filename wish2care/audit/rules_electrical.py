"""Cross-domain electrical rules derived from parsed board and source data."""
from __future__ import annotations

import re
from typing import Any



def _text(board: dict[str, Any]) -> str:
    return " ".join(str(item) for item in board.get("components", [])) + " " + " ".join(str(item) for item in board.get("pads", []))


def _has_part(board: dict[str, Any], *needles: str) -> bool:
    haystack = re.sub(r"[^a-z0-9]", "", _text(board).lower())
    return any(re.sub(r"[^a-z0-9]", "", needle.lower()) in haystack for needle in needles)


def _net_names(board: dict[str, Any]) -> set[str]:
    names = {str(item.get("netName", "")) for item in board.get("pads", []) if item.get("netName")}
    names.update(str(item.get("name", "")) for item in board.get("nets", []) if item.get("name"))
    return names


def _i2c_pullup_nets(board: dict[str, Any]) -> set[str]:
    result: set[str] = set()
    for component in board.get("components", []):
        value = " ".join(str(component.get(k, "")) for k in
                         ("value", "device_name", "catalog_id", "lcsc_id")).lower()
        if not re.search(r"(?<![\d.])(?:4\.7k|4k7|4700|10k|10000)(?!\d)|"
                         r"res_(?:4k7|10k)_basic|waf(?:4701|1002)|\bc(?:23162|25804)\b", value):
            continue
        pins = component.get("pin_nets") or {}
        if len(pins) != 2:
            continue
        nets = set(pins.values())
        if nets & {"3V3", "VDD"}:
            result.update(nets & {"I2C_SDA", "I2C_SCL", "SDA", "SCL"})
    return result


def _i2c_issues(board: dict[str, Any], firmware: dict[str, Any]) -> list[str]:
    addresses = firmware.get("i2c_addresses", [])
    problems = []
    if len(addresses) != len(set(addresses)):
        problems.append("I2C address collision")
    signals = _net_names(board)
    for component in board.get("components", []):
        signals.update((component.get("pin_nets") or {}).values())
    pairs = [{"I2C_SDA", "I2C_SCL"}, {"SDA", "SCL"}]
    required = [pair for pair in pairs if signals & pair]
    if not required and (addresses or firmware.get("i2c_calls")):
        problems.append("No I2C wiring found for firmware transaction")
    pulls = _i2c_pullup_nets(board)
    for pair in required:
        if pair - pulls:
            problems.append("Missing external I2C pull-up: " + ", ".join(sorted(pair - pulls)))
    for component in board.get("components", []):
        if not (component.get("lcsc_id") == "C77361" or component.get("catalog_id") == "temp_hum_sht30"):
            continue
        pins = component.get("pin_nets") or {}
        strapped = {"GND": "0x44", "3V3": "0x45", "VDD": "0x45"}.get(pins.get("2"))
        if not strapped or strapped not in addresses:
            problems.append(f"{component.get('ref')}: SHT30 ADDR selects {strapped or 'unknown'}; "
                            f"firmware expects {addresses}")
    return problems


def check_electrical(board: dict[str, Any], firmware: dict[str, Any]) -> list[dict[str, Any]]:
    violations: list[dict[str, Any]] = []
    text = firmware.get("text", "")
    nets = _net_names(board)
    buzzer = _has_part(board, "C255327", "GSD9605", "BUZZER")
    has_pwm = bool(re.search(r"\b(?:ledcWriteTone|ledcWrite|tone|pwm_set\w*|hal_pwm_set_tone_hz)"
                             r"\s*\(\s*(?!\s*(?:u?int\d+_t|int|unsigned|void)\b)", text))
    if buzzer and not has_pwm and ("BUZZER" in " ".join(nets) or re.search(r"gpio_(?:set_level|digitalWrite)", text)):
        violations.append({"code": "SBH-001", "message": "Passive buzzer is driven by DC GPIO without PWM"})
    if firmware.get("wifi") and (firmware.get("adc2_channels") or re.search(r"ADC2_CHANNEL_|GPIO(?:0|2|4|12|13|14|15|25|26|27).*ADC", text)):
        violations.append({"code": "SBH-002", "message": "ADC2 is used while Wi-Fi is enabled"})
    thresholds = firmware.get("adc_thresholds_mv", [])
    if any(value > 2450 or (index and value - thresholds[index - 1] < 150) for index, value in enumerate(thresholds)):
        violations.append({"code": "SBH-003", "message": "ADC state window is saturated or insufficiently separated"})
    violations.extend({"code": "SBH-004", "message": issue}
                      for issue in _i2c_issues(board, firmware))
    unsafe_ldo = any(str(item.get("catalog_id", "")) in {"reg_3v3", "C6186"} or "AMS1117" in str(item) or float(item.get("v_dropout_mv", 0) or 0) > 600 for item in board.get("components", []))
    if unsafe_ldo and ("VBAT" in nets or firmware.get("single_cell") or "BAT" in text.upper()):
        violations.append({"code": "SBH-005", "message": "LDO dropout is unsafe for a single lithium cell"})
    for config in firmware.get("gpio_config", {}).values():
        pin = config.get("gpio")
        if isinstance(pin, int) and pin in {34, 35, 36, 39} and "PULLUP_DISABLE" in str(config.get("pull", "")):
            if not any(str(name).upper() in {f"GPIO{pin}", str(pin)} for name in nets):
                violations.append({"code": "SBH-006", "message": f"GPIO{pin} input has no external pull resistor"})
    for component in board.get("components", []):
        catalog_id = str(component.get("catalog_id", ""))
        if catalog_id not in {"nmos_ao3400a", "pmos_ao3401a", "nmos_2n7002"}:
            continue
        pin_nets = {str(pin): str(net) for pin, net in (component.get("pin_nets") or {}).items()}
        gate_net = pin_nets.get("1")
        if not gate_net:
            continue
        expected_level = 0 if catalog_id == "pmos_ao3401a" else 1
        gate_tokens = {gate_net.upper(), f"PIN_{gate_net.upper()}"}
        if any(str(item.get("pin", "")).upper() in gate_tokens and item.get("level") != expected_level for item in firmware.get("gpio_levels", [])):
            violations.append({"code": "SBH-007", "message": "Firmware active polarity disagrees with transistor topology"})
            break
    inductive = _has_part(board, "MOTOR", "RELAY", "SOLENOID", "BUZZER")
    if inductive and not _has_part(board, "1N4148", "SS14", "FLYBACK"):
        violations.append({"code": "SBH-008", "message": "Inductive load has no flyback diode"})
    for component in board.get("components", []):
        catalog_id = component.get("catalog_id")
        pin_nets = {str(pin): str(net) for pin, net in (component.get("pin_nets") or {}).items()}
        if catalog_id == "diode_ss14":
            anode, cathode = pin_nets.get("2"), pin_nets.get("1")
            valid = anode in {"VBUS", "VBUS_PROT"} and cathode in {"VSYS", "VBAT"}
            short = {anode, cathode} & {"GND", "3V3"} and ({anode, cathode} & {"VBUS", "VBUS_PROT", "VBAT", "VSYS"})
            if (anode and cathode) and (not valid or short):
                violations.append({"code": "SBH-009", "message": "SS14 pin 2=A, pin 1=K polarity or rail short is invalid"})
                break
        if catalog_id == "pmos_ao3401a":
            gate, source, drain = pin_nets.get("1"), pin_nets.get("2"), pin_nets.get("3")
            valid = source == "VBAT" and drain == "VSYS" and gate not in {None, "VBAT", "VSYS", "VBUS", "VBUS_PROT", "3V3"}
            short = source in {"GND", "3V3"} or drain in {"GND", "3V3"} or (source in {"VBAT", "VSYS"} and drain in {"VBAT", "VSYS"} and source == drain)
            if source and drain and (not valid or short):
                violations.append({"code": "SBH-009", "message": "AO3401A pin 1=G, pin 2=S, pin 3=D OR-ing topology is invalid"})
                break
    return violations
