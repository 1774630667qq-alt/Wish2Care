"""Target-specific SBH rules over native board edges and real source statements."""
from __future__ import annotations

import re
from pathlib import Path

from shapely.geometry import LineString, Point, Polygon, box

from tools.eda_boundary.pour_clearance import _copper

from ..audit.firmware_ast import parse_firmware
from ..catalog import CATALOG
from .contracts import ActiveBuzzer, ExternalLoadContract
from .native import parse_native_epcb2
from .native_contracts import audit_radar


def _require(condition, detail):
    if not condition:
        raise ValueError(detail)


def _gpio(parts):
    mcu, = [p for p in parts.values() if p["catalog_id"].startswith("mcu_esp32_wroom")]
    roles = CATALOG[mcu["catalog_id"]]["pin_roles"]
    return {net: int(roles[pin][4:]) for pin, net in mcu["pin_nets"].items()
            if net and roles.get(pin, "").startswith("GPIO")}


def _layout(board):
    _require({k["layer"] for k in board.keepouts} == {1, 2} and
             {p["layer"] for p in board.pours} == {1, 2}, "incomplete dual-layer RF/pour geometry")
    problems = []
    for region in board.keepouts:
        shape = Polygon(region["polygon"], region["holes"])
        layer = region["layer"]
        _require(region.get("locked") and {"COMPONENT", "VIA", "TRACK", "FILL", "COPPER"}
                 <= set(region.get("prohibit", ())), "incomplete native copper prohibition")
        for pour in board.pours:
            if pour["layer"] != layer:
                continue
            if shape.intersects(Polygon(pour["polygon"], pour["holes"])):
                problems.append(f"layer {layer} POUR {pour['id']} intersects {region['id']}")
            copper, spokes = _copper(pour["pour_fill"])
            rf_mil = Polygon([(x / .0254, y / .0254) for x, y in region["polygon"]],
                             [[(x / .0254, y / .0254) for x, y in hole] for hole in region["holes"]])
            if rf_mil.intersects(copper) or (not spokes.is_empty and rf_mil.distance(spokes) <= 5):
                problems.append(f"layer {layer} POURED {pour['id']} in RF keepout")
        for part in board.components.values():
            if part["layer"] != layer or part["catalog_id"].startswith("mcu_esp32_wroom"):
                continue
            catalog = CATALOG[part["catalog_id"]]
            w, h = catalog["body_width_mm"] / 2, catalog["body_height_mm"] / 2
            if part["angle"] % 180:
                w, h = h, w
            x, y = part["x_mm"], part["y_mm"]
            if shape.intersects(box(x - w, y - h, x + w, y + h)):
                problems.append(f"{part['ref']} body in RF keepout")
        for fill in board.fills:
            if fill["layerId"] == layer and shape.intersects(Polygon(fill["polygon"], fill["holes"])):
                problems.append(f"layer {layer} FILL {fill['id']} in RF keepout")
        for track in board.tracks:
            if track["layerId"] == layer:
                line = LineString([(track[k + "X"] * .0254, track[k + "Y"] * .0254) for k in ("start", "end")])
                if shape.distance(line) <= track["width"] * .0127:
                    problems.append(f"layer {layer} track {track['id']} in RF keepout")
        for via in board.vias:
            if shape.distance(Point(via["centerX"] * .0254, via["centerY"] * .0254)) <= via["viaDiameter"] * .0127:
                problems.append(f"via {via['id']} in RF keepout")
    return problems


def _rule(code, board, fw, profile):
    parts = board.components
    text = fw["text"]
    gpio = _gpio(parts)
    pins = fw["pin_macros"]
    _require(all(name.removeprefix("PIN_") in gpio for name in pins), "target does not match native MCU nets")
    issues = []
    if code == "SBH-001":
        buzzer, = [p for p in parts.values() if p["lcsc_id"] == ActiveBuzzer().lcsc_id]
        _require(gpio["BUZZER_PWM"] == pins["PIN_BUZZER_PWM"] and
                 any(p["catalog_id"] == "nmos_ao3400a" and p["pin_nets"]["1"] == "BUZZER_PWM"
                     and p["pin_nets"]["3"] == buzzer["pin_nets"]["2"] for p in parts.values()),
                 "unbound buzzer gate")
        cadence = re.search(r"hal_gpio_write\(PIN_BUZZER_PWM,\s*alarm\s*&&\s*hal_time_ms\(\)\s*%\s*(\d+)U\s*<\s*(\d+)U\)", text)
        tone = re.search(r"hal_pwm_set_tone_hz\(0U,\s*([^;]+)\);", text)
        if tone:
            _require("return PIN_BUZZER_PWM;" in text and "ledc_set_freq(" in text, "unbound tone channel")
            drive = {"mode": "pwm", "sweep": bool("?" in tone[1] or "tone" in tone[1])}
        elif cadence:
            period, on = map(int, cadence.groups())
            drive = {"mode": "cadence", "on_ms": on, "off_ms": period - on}
        else:
            raise ValueError("missing buzzer drive statement")
        issues = [v["code"] + " " + v["message"] for v in ActiveBuzzer().validate_drive(drive)["violations"]]
    elif code == "SBH-002":
        analog = {net: pin for net, pin in gpio.items() if net.endswith("_ADC")}
        _require(analog and "esp_now_init()" in text and "hal_mesh_broadcast(" in text, "missing radio/ADC paths")
        for net, pin in analog.items():
            _require("PIN_" + net in pins, f"missing pin binding {net}")
            if pin in {0, 2, 4, 12, 13, 14, 15, 25, 26, 27}:
                issues.append(f"{net} routed to ADC2 GPIO{pin} with ESP-NOW")
    elif code == "SBH-003":
        limits = re.findall(r"const float (short|panic|armed)_hi\s*=\s*previous\s*==\s*CARE_EOLR_\w+\s*\?\s*([\d.]+)f\s*:\s*([\d.]+)f", text)
        _require([name for name, _, _ in limits] == ["short", "panic", "armed"], "missing EOLR hysteresis thresholds")
        for net in ("EOLR1_ADC", "EOLR2_ADC"):
            _require(gpio[net] == pins["PIN_" + net] and f"hal_adc1_read_mv(PIN_{net})" in text, "missing EOLR read")
            legs = {}
            for p in parts.values():
                if p["catalog_id"].startswith("res_") and net in p["pin_nets"].values():
                    other, = set(p["pin_nets"].values()) - {net}
                    legs[other] = float(p["value"].removesuffix("kΩ"))
            open_v = 3.3 * legs["GND"] / (legs["GND"] + legs["3V3"])
            if open_v > 2.45 or max(map(float, limits[-1][1:])) >= min(2.45, open_v):
                issues.append(f"{net} open {open_v:.4f} V beyond ADC or classifier window {limits[-1][1:]}")
    elif code == "SBH-004":
        sensor, = [p for p in parts.values() if p["lcsc_id"] == "C77361"]
        _require(fw["i2c_addresses"] and fw["i2c_calls"], "missing I2C address/call")
        if {"GND": "0x44", "3V3": "0x45"}[sensor["pin_nets"]["2"]] not in fw["i2c_addresses"]:
            issues.append("SHT30 address strap conflicts with firmware")
        for pin in ("1", "4"):
            net = sensor["pin_nets"][pin]
            _require(gpio[net] == pins["PIN_" + net], "unbound I2C signal")
            if not any(p["catalog_id"] in {"res_4k7_basic", "res_10k_basic"} and
                       set(p["pin_nets"].values()) == {net, "3V3"} for p in parts.values()):
                issues.append(f"{net} lacks external pull-up")
    elif code == "SBH-005":
        found = False
        for p in parts.values():
            catalog = CATALOG[p["catalog_id"]]
            power = {role: p["pin_nets"].get(pin) for pin, role in catalog["pin_roles"].items()}
            if power.get("VIN") == "VBAT" and power.get("VOUT") == "3V3":
                found = True
                if catalog["v_dropout_mv"] > 500:
                    issues.append(f"{p['ref']} {p['lcsc_id']} single-cell dropout {catalog['v_dropout_mv']} mV")
        _require(found, "no VBAT to 3V3 regulator")
    elif code == "SBH-006":
        _require("gpio_set_direction(" in text and "hal_adc1_read_mv(" in text, "missing GPIO driver")
        for net, pin in gpio.items():
            if 34 <= pin <= 39:
                macro = "PIN_" + net
                _require(pins[macro] == pin, "unbound input-only GPIO")
                config = fw["gpio_config"].get(macro, {})
                if "OUTPUT" in config.get("direction", "") or "PULLUP_ENABLE" in config.get("pull", ""):
                    issues.append(f"{net} GPIO{pin} is input-only without internal pull-up")
    elif code == "SBH-007":
        gate = "MMWAVE_PWR_GATE"
        transistor, = [p for p in parts.values() if p["catalog_id"] == "nmos_ao3400a" and p["pin_nets"]["1"] == gate]
        _require(transistor["pin_nets"]["2"] == "GND" and gpio[gate] == pins["PIN_" + gate]
                 and "hal_gpio_write(PIN_MMWAVE_PWR_GATE, bathroom.mmwave_power_gate)" in text, "unbound gate polarity")
        level, = re.findall(r"output->mmwave_power_gate\s*=\s*(!?)\(?input\.occupied\s*\|\|\s*input\.door_open\)?;", text)
        if level == "!":
            issues.append(f"{transistor['ref']} active-high low-side gate inverted in firmware")
    elif code == "SBH-008":
        load, = [p for p in parts.values() if p["lcsc_id"] == ActiveBuzzer().lcsc_id]
        cathode, anode = (load["pin_nets"][n] for n in ("1", "2"))
        _require(cathode and anode and cathode != anode, "missing buzzer terminals")
        if not any(p["catalog_id"] == "diode_1n4148w" and p["pin_nets"]["1"] == cathode
                   and p["pin_nets"]["2"] == anode for p in parts.values()):
            issues.append(f"{load['ref']} no flyback diode from {anode} to {cathode}")
    elif code == "SBH-009":
        diode, = [p for p in parts.values() if p["catalog_id"] == "diode_ss14"]
        nets = diode["pin_nets"]
        _require(nets["1"] and nets["2"], "missing SS14 terminals")
        if nets["1"] != "VSYS" or nets["2"] not in {"VBUS_PROT", "VBUS"}:
            issues.append(f"{diode['ref']} SS14 cathode {nets['1']} anode {nets['2']}")
    elif code == "SBH-010":
        issues = _layout(board)
    elif code == "SBH-011":
        ref, = [ref for ref, load in board.loads.items() if load.load_id == "mmwave_presence"]
        result = audit_radar(board, ref, profile if profile is not None else board.loads[ref])
        _require(not result["blocked"], str(result["blocked"]))
        issues = [v["code"] for v in result["violations"]]
    else:
        raise ValueError(f"unknown rule {code}")
    return issues


def audit_native_rule(code: str, pcb: Path, firmware: Path, target: str,
                      profile: ExternalLoadContract | None = None) -> dict:
    """Audit an explicitly applicable rule. Insufficient evidence cannot earn a kill."""
    try:
        board = parse_native_epcb2(pcb)
        fw = parse_firmware(firmware, target=target)
        _require(fw["pin_macros"] and "void loop(void)" in fw["text"], "missing target source or GPIO definitions")
        issues = _rule(code, board, fw, profile)
    except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
        reason = f"{Path(exc.filename).name}: {exc.strerror}" if isinstance(exc, OSError) and exc.filename else str(exc)
        return {"rule": code, "status": "BLOCKED", "applicable": True, "inputs_complete": False,
                "executed": False, "detected": False, "reason": reason, "violations": []}
    return {"rule": code, "status": "FAIL" if issues else "PASS", "applicable": True,
            "inputs_complete": True, "executed": True, "detected": bool(issues), "violations": issues}
