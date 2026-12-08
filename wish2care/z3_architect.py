"""Formal-ish ESP32 multi-board pin allocator with a deterministic fallback."""
from __future__ import annotations
from typing import Any

try:
    from z3 import Abs, Int, Optimize, Or, sat
except ImportError:  # pragma: no cover
    Abs = Int = Optimize = Or = sat = None

ADC1 = {32, 33, 34, 35, 36, 39}
ADC2 = {0, 2, 4, 12, 13, 14, 15, 25, 26, 27}
FLASH = set(range(6, 12))
STRAPPING = {0, 2, 4, 5, 12, 15}
RTC = {0, 2, 4, 12, 13, 14, 15, 25, 26, 27, 32, 33, 34, 35, 36, 39}


def solve_architecture(requirements: dict[str, Any] | None = None, *, gpio_count: int = 40) -> dict[str, Any]:
    requirements = requirements or {}
    analog = list(requirements.get("analog_channels", ["CT_HI_ADC", "CT_LO_ADC", "EOLR_ADC", "WATER_ADC", "ALS_ADC"]))
    digital = list(requirements.get("digital_channels", ["DOOR_CONTACT", "MMWAVE_RX", "I2C_SDA", "I2C_SCL", "BUZZER_PWM", "NIGHT_LIGHT_PWM", "RS485_RX", "RS485_TX"]))
    assignments: dict[str, int] = {}
    wifi = bool(requirements.get("wifi", True))
    if Optimize is not None:
        names = analog + digital
        pins = {name: Int(f"gpio_{index}") for index, name in enumerate(names)}
        opt = Optimize()
        for variable in pins.values(): opt.add(variable >= 0, variable < gpio_count, Or(*[variable == value for value in range(gpio_count)]))
        opt.add(*[pins[a] != pins[b] for index, a in enumerate(names) for b in names[index + 1:]])
        for name in analog:
            candidates = sorted(ADC1 if wifi else ADC1 | ADC2)
            candidates = [value for value in candidates if value < gpio_count]
            opt.add(Or(*[pins[name] == value for value in candidates]))
        for name in digital:
            candidates = [value for value in range(1, gpio_count) if value not in FLASH and value not in STRAPPING]
            opt.add(Or(*[pins[name] == value for value in candidates]))
        door = requirements.get("door_wakeup", "DOOR_CONTACT")
        if door in pins: opt.add(Or(*[pins[door] == value for value in sorted(RTC) if value < gpio_count and value not in STRAPPING]))
        opt.minimize(sum(Abs(variable - 20) for variable in pins.values()))
        if opt.check() == sat:
            model = opt.model(); assignments = {name: int(model.eval(variable).as_long()) for name, variable in pins.items()}
            return {"status": "sat", "assignments": assignments, "analog_adc": "ADC1" if wifi else "ADC1/ADC2", "solver": "z3.Optimize", "forbidden": {"ADC2": sorted(ADC2), "flash": sorted(FLASH), "strapping": sorted(STRAPPING)}, "objective": sum(abs(pin - 20) for pin in assignments.values())}
        return {"status": "unsat", "unsat_core": ["gpio_capacity_or_hardware_constraints"], "assignments": {}, "solver": "z3.Optimize"}
    available_adc = [pin for pin in sorted(ADC1) if pin < gpio_count]
    if len(available_adc) < len(analog):
        return {"status": "unsat", "unsat_core": ["analog_channels_require_ADC1", "ADC1_capacity"], "assignments": {}}
    for name, pin in zip(analog, available_adc):
        assignments[name] = pin
    available = [pin for pin in range(1, gpio_count) if pin not in FLASH and pin not in STRAPPING and pin not in assignments.values() and pin not in {34, 35, 36, 39}]
    for name, pin in zip(digital, available):
        assignments[name] = pin
    door = requirements.get("door_wakeup", "DOOR_CONTACT")
    if door in assignments and assignments[door] not in RTC:
        rtc = next((pin for pin in sorted(RTC) if pin not in STRAPPING and pin not in assignments.values()), None)
        if rtc is None:
            return {"status": "unsat", "unsat_core": ["door_wakeup_requires_RTC_GPIO"], "assignments": assignments}
        assignments[door] = rtc
    return {"status": "sat", "assignments": assignments, "analog_adc": "ADC1", "forbidden": {"ADC2": sorted(ADC2), "flash": sorted(FLASH), "strapping": sorted(STRAPPING)}, "objective": sum(abs(pin - 20) for pin in assignments.values())}


def architect(requirements: dict[str, Any] | None = None) -> dict[str, Any]:
    return solve_architecture(requirements)
