from __future__ import annotations
import re
from pathlib import Path
from typing import Any


def parse_firmware(path: str | Path) -> dict[str, Any]:
    root = Path(path)
    sources = list(root.rglob("*.c")) + list(root.rglob("*.cpp")) + list(root.rglob("*.h")) if root.is_dir() else [root]
    text = "\n".join(source.read_text(encoding="utf-8", errors="replace") for source in sources if source.is_file())
    gpio_writes = []
    gpio_config: dict[str, dict[str, Any]] = {}
    macros = {name: int(value) for name, value in re.findall(r"#define\s+(PIN_[A-Za-z0-9_]+|GPIO_?\d+)\s+(\d+)", text)}
    for match in re.finditer(r"gpio_set_level\s*\(\s*(PIN_[A-Za-z0-9_]+|GPIO_?\d+|\d+)\s*,\s*(\d+)\s*\)", text):
        raw_pin, level = match.groups()
        digits = re.fullmatch(r"(?:GPIO_?)?(\d+)", raw_pin)
        gpio_writes.append({"gpio": int(digits.group(0)) if digits else raw_pin, "pin_macro": raw_pin, "level": int(level), "line": text[:match.start()].count("\n") + 1})
    def gpio_number(raw: str) -> int | str:
        token = raw.strip()
        if token in macros:
            return macros[token]
        match = re.fullmatch(r"GPIO_?(\d+)", token)
        return int(match.group(1)) if match else token
    for match in re.finditer(r"gpio_set_direction\s*\(\s*([^,]+),\s*([^\)]+)\)", text):
        pin, direction = match.groups(); gpio_config[pin.strip()] = {"direction": direction.strip(), "gpio": gpio_number(pin)}
    for match in re.finditer(r"gpio_set_pull_mode\s*\(\s*([^,]+),\s*([^\)]+)\)", text):
        pin, pull = match.groups(); gpio_config.setdefault(pin.strip(), {"gpio": gpio_number(pin)})["pull"] = pull.strip()
    pwm_matches = list(re.finditer(r"ledc_(?:timer|channel)_config|pwm_set|pwm_set_tone", text))
    pwm = bool(pwm_matches)
    pwm_frequencies = [int(value) for value in re.findall(r"(?:freq_hz|frequency|hz)\s*[:=]\s*(\d+)", text, re.I)]
    adc_channels = sorted({int(value) for value in re.findall(r"ADC1_CHANNEL_(\d+)", text)})
    adc2_channels = sorted({int(value) for value in re.findall(r"ADC2_CHANNEL_(\d+)", text)})
    i2c_addresses = sorted(re.findall(r"0x[0-9A-Fa-f]{2}", text))
    polarity = []
    for match in re.finditer(r"gpio_get_level\s*\(\s*([^\)]+)\)\s*==\s*(0|1)", text): polarity.append({"pin": match.group(1).strip(), "active_level": int(match.group(2))})
    gpio_levels = [{"pin": match.group(1).strip(), "level": int(match.group(2)), "line": text[:match.start()].count("\n") + 1} for match in re.finditer(r"(?:gpio_set_level|digitalWrite)\s*\(\s*([^,]+),\s*(0|1)\s*\)", text)]
    attenuations = {int(channel): value for channel, value in re.findall(r"ADC\d+_CHANNEL_(\d+).*?ADC_ATTEN_([A-Z0-9_]+)", text)}
    thresholds = [float(value) for value in re.findall(r"(?:threshold|THRESHOLD|ADC_WINDOW)[A-Za-z_]*\s*[=:]\s*([0-9]+(?:\.[0-9]+)?)", text)]
    return {"schema": "wish2care.firmware-ast/v2", "sources": [str(path) for path in sources], "gpio_writes": gpio_writes, "gpio_levels": gpio_levels, "gpio_config": gpio_config, "pin_macros": macros, "polarity_checks": polarity, "pwm": pwm, "pwm_frequencies_hz": pwm_frequencies, "adc1_channels": adc_channels, "adc2_channels": adc2_channels, "adc_attenuation": attenuations, "adc_thresholds_mv": thresholds, "i2c_addresses": i2c_addresses, "wifi": bool(re.search(r"esp_wifi|WIFI|WiFi", text)), "esp_now": bool(re.search(r"esp_now|ESP_NOW", text)), "deep_sleep": bool(re.search(r"deep_sleep|RTC_GPIO", text)), "text": text}
