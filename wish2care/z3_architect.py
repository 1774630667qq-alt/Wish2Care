"""Deterministic ESP32-WROOM GPIO allocation with physical pin truth."""
from __future__ import annotations

from typing import Any

try:
    from z3 import Bool, BoolVal, Distinct, Int, Or, Solver, sat
except ImportError:  # pragma: no cover
    Bool = BoolVal = Distinct = Int = Or = Solver = sat = None

NON_EXISTENT_WROOM_GPIOS = {20, 24, 28, 29, 30, 31, 37, 38}
FLASH_SPI_GPIOS = {6, 7, 8, 9, 10, 11}
UART0_CONSOLE_GPIOS = {1, 3}
STRAPPING_GPIOS = {0, 2, 5, 12, 15}
INPUT_ONLY_GPIOS = {34, 35, 36, 39}
ADC1_VALID_GPIOS = {32, 33, 34, 35, 36, 39}
RTC_WAKE_SAFE_GPIOS = {4, 13, 14, 25, 26, 27, 32, 33, 34, 35, 36, 39}

# GPIO -> offline lceda-std ESP32-WROOM-32U symbol pin number.
ESP32_WROOM_GPIO_SYMBOL_PINS = {
    36: "4", 39: "5", 34: "6", 35: "7", 32: "8", 33: "9",
    25: "10", 26: "11", 27: "12", 14: "13", 12: "14", 13: "16",
    15: "23", 2: "24", 0: "25", 4: "26", 16: "27", 17: "28",
    5: "29", 18: "30", 19: "31", 21: "33", 22: "36", 23: "37", 3: "34", 1: "35",
}

OUTPUT_FUNCTIONS = {
    "BAT_ADC_EN", "BUZZER_PWM", "NIGHT_LIGHT_PWM", "VIB_DRIVE",
    "I2C_SDA", "I2C_SCL", "RS485_TX", "RS485_DE", "MMWAVE_PWR_GATE",
    "STATUS_LED_G", "STATUS_LED_R", "LED_R", "LED_G", "LED_A", "LED_W",
}


def gpio_to_symbol_pin(gpio: int) -> str | None:
    return ESP32_WROOM_GPIO_SYMBOL_PINS.get(int(gpio))


def _tracked(solver, constraint, name: str) -> None:
    solver.assert_and_track(constraint, Bool(name))


def _physical_gpio_domain(gpio_count: int) -> list[int]:
    return [gpio for gpio in range(gpio_count)
            if gpio not in NON_EXISTENT_WROOM_GPIOS
            and gpio not in FLASH_SPI_GPIOS
            and gpio not in UART0_CONSOLE_GPIOS
            and gpio not in STRAPPING_GPIOS]


def solve_architecture(requirements: dict[str, Any] | None = None, *, gpio_count: int = 40) -> dict[str, Any]:
    requirements = requirements or {}
    analog = list(requirements.get("analog_channels", ["CT_HI_ADC", "CT_LO_ADC", "EOLR_ADC", "WATER_ADC", "ALS_ADC", "VBUS_SENSE_ADC"]))
    digital = list(requirements.get("digital_channels", ["DOOR_CONTACT", "MMWAVE_RX", "I2C_SDA", "I2C_SCL", "BUZZER_PWM", "NIGHT_LIGHT_PWM", "RS485_RX", "RS485_TX"]))
    names = analog + digital
    wifi = bool(requirements.get("wifi", True))
    physical = _physical_gpio_domain(gpio_count)
    fixed = requirements.get("fixed_gpio")
    if fixed is not None:
        if set(fixed) != set(names) or any(type(v) is not int for v in fixed.values()):
            raise ValueError("fixed_gpio must specify exactly one integer for each channel")
        if Solver is None:
            invalid = [k for k, v in fixed.items() if v not in physical or not gpio_to_symbol_pin(v)
                       or k in analog and v not in ADC1_VALID_GPIOS
                       or k in OUTPUT_FUNCTIONS and v in INPUT_ONLY_GPIOS
                       or k == requirements.get("door_wakeup") and v not in RTC_WAKE_SAFE_GPIOS]
            if invalid or len(set(fixed.values())) != len(names):
                return {"status": "unsat", "unsat_core": invalid or ["unique_gpio_assignments"],
                        "assignments": {}, "gpio_to_symbol_pin": {}}
            return {"status": "sat", "assignments": dict(fixed), "solver": "fixed-domain-check",
                    "gpio_to_symbol_pin": {k: gpio_to_symbol_pin(v) for k, v in fixed.items()},
                    "forbidden": _forbidden(), "analog_adc": "ADC1"}
    if Solver is None:
        return _fallback(names, analog, physical)
    solver = Solver()
    variables = {name: Int(f"gpio_{index}") for index, name in enumerate(names)}
    for name, variable in variables.items():
        if fixed is not None:
            _tracked(solver, variable == fixed[name], f"pcb_gpio_{name}")
        _tracked(solver, Or(*[variable == value for value in physical]), f"physical_domain_{name}")
        if name in analog:
            allowed = sorted(ADC1_VALID_GPIOS & set(physical))
            if not wifi:
                allowed += [pin for pin in sorted({4, 13, 14, 25, 26, 27}) if pin in physical]
            _tracked(solver, Or(*[variable == value for value in sorted(set(allowed))]), f"adc_domain_{name}")
        elif name in OUTPUT_FUNCTIONS:
            allowed = [pin for pin in physical if pin not in INPUT_ONLY_GPIOS]
            _tracked(solver, Or(*[variable == value for value in allowed]), f"output_domain_{name}")
    _tracked(solver, BoolVal(len(variables) == len(names)), "channel_count")
    if variables:
        _tracked(solver, Distinct(*variables.values()), "unique_gpio_assignments")
    door = requirements.get("door_wakeup")
    if door in variables:
        allowed = sorted(RTC_WAKE_SAFE_GPIOS & set(physical))
        _tracked(solver, Or(*[variables[door] == value for value in allowed]), "door_requires_rtc_gpio")
    if solver.check() != sat:
        return {"status": "unsat", "unsat_core": [str(item) for item in solver.unsat_core()], "assignments": {}, "gpio_to_symbol_pin": {}, "solver": "z3.Solver", "forbidden": _forbidden()}
    model = solver.model()
    assignments = {name: model.eval(variable).as_long() for name, variable in variables.items()}
    return {
        "status": "sat", "assignments": assignments,
        "gpio_to_symbol_pin": {name: gpio_to_symbol_pin(gpio) for name, gpio in assignments.items()},
        "analog_adc": "ADC1" if wifi else "ADC1/ADC2", "solver": "z3.Solver",
        "forbidden": _forbidden(), "objective": sum(abs(pin - 20) for pin in assignments.values()),
    }


def _forbidden() -> dict[str, list[int]]:
    return {"nonexistent": sorted(NON_EXISTENT_WROOM_GPIOS), "input_only": sorted(INPUT_ONLY_GPIOS),
            "ADC2": sorted({0, 2, 4, 12, 13, 14, 15, 25, 26, 27}), "flash": sorted(FLASH_SPI_GPIOS),
            "uart0": sorted(UART0_CONSOLE_GPIOS), "strapping": sorted(STRAPPING_GPIOS)}


def _fallback(names: list[str], analog: list[str], physical: list[int]) -> dict[str, Any]:
    candidates = [pin for pin in sorted(ADC1_VALID_GPIOS) if pin in physical]
    if len(candidates) < len(analog):
        return {"status": "unsat", "unsat_core": ["adc_domain_capacity"], "assignments": {}}
    assignments = dict(zip(analog, candidates))
    digital = [pin for pin in physical if pin not in INPUT_ONLY_GPIOS and pin not in assignments.values()]
    if len(digital) < len(names) - len(analog):
        return {"status": "unsat", "unsat_core": ["digital_domain_capacity"], "assignments": assignments}
    assignments.update(zip([name for name in names if name not in assignments], digital))
    return {"status": "sat", "assignments": assignments, "gpio_to_symbol_pin": {name: gpio_to_symbol_pin(gpio) for name, gpio in assignments.items()}, "analog_adc": "ADC1", "solver": "deterministic-fallback", "forbidden": _forbidden()}


DEFAULT_FAMILY_REQUIREMENTS = {
    "CareCore-Hub": {"analog_channels": ["CT_HI_ADC", "CT_LO_ADC", "EOLR1_ADC", "EOLR2_ADC", "VBUS_SENSE_ADC", "BAT_ADC"], "digital_channels": ["BAT_ADC_EN", "I2C_SDA", "I2C_SCL", "BUZZER_PWM", "NIGHT_LIGHT_PWM", "RS485_TX", "RS485_RX", "RS485_DE", "STATUS_LED_G", "STATUS_LED_R", "LOCAL_ACK_BTN"]},
    "CareSentinel-Wet": {"analog_channels": ["WATER_ADC", "BAT_ADC"], "digital_channels": ["DOOR_CONTACT", "MMWAVE_PWR_GATE", "MMWAVE_OUT", "I2C_SDA", "I2C_SCL", "BAT_ADC_EN", "STATUS_LED_G", "TEST_BTN"], "door_wakeup": "DOOR_CONTACT"},
    "CarePager-Mate": {"analog_channels": ["VBUS_SENSE_ADC", "BAT_ADC"], "digital_channels": ["BUZZER_PWM", "VIB_DRIVE", "RS485_TX", "RS485_RX", "RS485_DE", "ACK_BTN", "LED_R", "LED_G", "LED_A", "LED_W", "BAT_ADC_EN"]},
}


# Electrical contract read from the three PCB PAD_NET tables (staging 560f418).
# Solving the generic constraints again, even within one process, may choose
# another valid model. It must never silently move a net off its actual pad.
PCB_GPIO = {
    "CareCore-Hub": {
        "CT_HI_ADC": 39, "CT_LO_ADC": 36, "EOLR1_ADC": 35, "EOLR2_ADC": 34,
        "VBUS_SENSE_ADC": 33, "BAT_ADC": 32, "BAT_ADC_EN": 25, "I2C_SDA": 23,
        "I2C_SCL": 22, "BUZZER_PWM": 21, "NIGHT_LIGHT_PWM": 19, "RS485_TX": 18,
        "RS485_RX": 17, "RS485_DE": 16, "STATUS_LED_G": 14, "STATUS_LED_R": 13,
        "LOCAL_ACK_BTN": 4,
    },
    "CareSentinel-Wet": {
        "WATER_ADC": 39, "BAT_ADC": 34, "DOOR_CONTACT": 32, "MMWAVE_PWR_GATE": 27,
        "MMWAVE_OUT": 19, "I2C_SDA": 16, "I2C_SCL": 4, "BAT_ADC_EN": 33,
        "STATUS_LED_G": 22, "TEST_BTN": 14,
    },
    "CarePager-Mate": {
        "VBUS_SENSE_ADC": 35, "BAT_ADC": 36, "BUZZER_PWM": 18, "VIB_DRIVE": 27,
        "RS485_TX": 21, "RS485_RX": 17, "RS485_DE": 13, "ACK_BTN": 14,
        "LED_R": 16, "LED_G": 4, "LED_A": 26, "LED_W": 23, "BAT_ADC_EN": 32,
    },
}
for _name, _pins in PCB_GPIO.items():
    DEFAULT_FAMILY_REQUIREMENTS[_name]["fixed_gpio"] = _pins


def solve_family_architecture(board_requirements: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    requirements = board_requirements or DEFAULT_FAMILY_REQUIREMENTS
    return {name: solve_architecture(req) for name, req in requirements.items()}


def architect(requirements: dict[str, Any] | None = None) -> dict[str, Any]:
    return solve_architecture(requirements)
