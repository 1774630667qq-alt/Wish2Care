"""Z3-backed ESP32 pin allocation with hardware-aware unsat diagnostics."""
from __future__ import annotations

from typing import Any

try:
    from z3 import Bool, BoolVal, Int, Or, Solver, sat
except ImportError:  # pragma: no cover
    Bool = BoolVal = Int = Or = Solver = sat = None

ADC1 = {32, 33, 34, 35, 36, 39}
ADC2 = {0, 2, 4, 12, 13, 14, 15, 25, 26, 27}
FLASH = set(range(6, 12))
STRAPPING = {0, 2, 4, 5, 12, 15}
RTC = {0, 2, 4, 12, 13, 14, 15, 25, 26, 27, 32, 33, 34, 35, 36, 39}
INPUT_ONLY = {34, 35, 36, 39}

OUTPUT_FUNCTIONS = {"BUZZER_PWM", "NIGHT_LIGHT_PWM", "VIB_DRIVE", "I2C_SDA", "I2C_SCL", "RS485_TX", "RS485_DE", "MMWAVE_PWR_GATE", "STATUS_LED_R", "STATUS_LED_G", "STATUS_LED_B", "STATUS_LED_W"}


def _tracked(solver, constraint, name: str) -> None:
    solver.assert_and_track(constraint, Bool(name))


def solve_architecture(requirements: dict[str, Any] | None = None, *, gpio_count: int = 40) -> dict[str, Any]:
    requirements = requirements or {}
    analog = list(requirements.get("analog_channels", ["CT_HI_ADC", "CT_LO_ADC", "EOLR_ADC", "WATER_ADC", "ALS_ADC", "VBUS_SENSE"]))
    digital = list(requirements.get("digital_channels", ["DOOR_CONTACT", "MMWAVE_RX", "I2C_SDA", "I2C_SCL", "BUZZER_PWM", "NIGHT_LIGHT_PWM", "RS485_RX", "RS485_TX"]))
    names = analog + digital
    wifi = bool(requirements.get("wifi", True))
    if Solver is None:
        return _fallback(names, analog, gpio_count)
    solver = Solver()
    variables = {name: Int(f"gpio_{index}") for index, name in enumerate(names)}
    for name, variable in variables.items():
        _tracked(solver, Or(*[variable == value for value in range(gpio_count)]), f"range_{name}")
        if name in analog:
            allowed = sorted(pin for pin in ADC1 if pin < gpio_count)
            if not wifi:
                allowed += [pin for pin in sorted(ADC2) if pin < gpio_count]
            _tracked(solver, Or(*[variable == value for value in sorted(set(allowed))]), f"adc_domain_{name}")
        else:
            allowed = [pin for pin in range(gpio_count) if pin not in FLASH and pin not in STRAPPING]
            if name in OUTPUT_FUNCTIONS:
                allowed = [pin for pin in allowed if pin not in INPUT_ONLY]
            _tracked(solver, Or(*[variable == value for value in allowed]), f"digital_domain_{name}")
    _tracked(solver, BoolVal(len(variables) == len(names)), "channel_count")
    if variables:
        _tracked(solver, __import__("z3").Distinct(*variables.values()), "unique_gpio_assignments")
    door = requirements.get("door_wakeup", "DOOR_CONTACT")
    if door in variables:
        _tracked(solver, Or(*[variables[door] == value for value in sorted(RTC) if value < gpio_count and value not in STRAPPING]), "door_requires_rtc_gpio")
    if solver.check() != sat:
        return {"status": "unsat", "unsat_core": [str(item) for item in solver.unsat_core()], "assignments": {}, "solver": "z3.Solver", "forbidden": {"input_only": sorted(INPUT_ONLY), "ADC2": sorted(ADC2), "flash": sorted(FLASH), "strapping": sorted(STRAPPING)}}
    model = solver.model()
    assignments = {name: model.eval(variable).as_long() for name, variable in variables.items()}
    return {"status": "sat", "assignments": assignments, "analog_adc": "ADC1" if wifi else "ADC1/ADC2", "solver": "z3.Solver", "forbidden": {"input_only": sorted(INPUT_ONLY), "ADC2": sorted(ADC2), "flash": sorted(FLASH), "strapping": sorted(STRAPPING)}, "objective": sum(abs(pin - 20) for pin in assignments.values())}


def _fallback(names: list[str], analog: list[str], gpio_count: int) -> dict[str, Any]:
    candidates = [pin for pin in sorted(ADC1) if pin < gpio_count]
    if len(candidates) < len(analog):
        return {"status": "unsat", "unsat_core": ["adc_domain_capacity"], "assignments": {}}
    assignments = dict(zip(analog, candidates))
    digital = [pin for pin in range(gpio_count) if pin not in FLASH | STRAPPING | INPUT_ONLY and pin not in assignments.values()]
    if len(digital) < len(names) - len(analog):
        return {"status": "unsat", "unsat_core": ["digital_domain_capacity"], "assignments": assignments}
    assignments.update(zip([name for name in names if name not in assignments], digital))
    return {"status": "sat", "assignments": assignments, "analog_adc": "ADC1", "solver": "deterministic-fallback", "forbidden": {"input_only": sorted(INPUT_ONLY)}}


def solve_family_architecture(board_requirements: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    board_requirements = board_requirements or {"CareCore-Hub": {}, "CareSentinel-Wet": {"analog_channels": ["WATER_ADC"], "digital_channels": ["DOOR_CONTACT", "MMWAVE_PWR_GATE"]}, "CarePager-Mate": {"analog_channels": [], "digital_channels": ["BUZZER_PWM", "VIB_DRIVE", "RS485_TX", "RS485_DE"]}}
    return {name: solve_architecture(req) for name, req in board_requirements.items()}


def architect(requirements: dict[str, Any] | None = None) -> dict[str, Any]:
    return solve_architecture(requirements)
