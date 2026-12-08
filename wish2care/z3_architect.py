"""Formal-ish ESP32 multi-board pin allocator with a deterministic fallback."""
from __future__ import annotations
from typing import Any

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
