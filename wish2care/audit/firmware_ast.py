from __future__ import annotations
import re
from pathlib import Path
from typing import Any


def parse_firmware(path: str | Path) -> dict[str, Any]:
    root = Path(path)
    sources = list(root.rglob("*.c")) + list(root.rglob("*.h")) if root.is_dir() else [root]
    text = "\n".join(source.read_text(encoding="utf-8", errors="replace") for source in sources if source.is_file())
    gpio_writes = []
    for match in re.finditer(r"gpio_set_level\s*\(\s*(PIN_[A-Za-z0-9_]+|GPIO_?\d+|\d+)\s*,\s*(\d+)\s*\)", text):
        raw_pin, level = match.groups()
        digits = re.fullmatch(r"(?:GPIO_?)?(\d+)", raw_pin)
        gpio_writes.append({"gpio": int(digits.group(0)) if digits else raw_pin, "pin_macro": raw_pin, "level": int(level), "line": text[:match.start()].count("\n") + 1})
    pwm = bool(re.search(r"ledc_(?:timer|channel)_config|pwm_set|pwm_set_tone", text))
    adc_channels = sorted({int(value) for value in re.findall(r"ADC1_CHANNEL_(\d+)", text)})
    adc2_channels = sorted({int(value) for value in re.findall(r"ADC2_CHANNEL_(\d+)", text)})
    i2c_addresses = sorted(set(re.findall(r"0x[0-9A-Fa-f]{2}", text)))
    return {"schema": "wish2care.firmware-ast/v1", "sources": [str(path) for path in sources], "gpio_writes": gpio_writes, "pwm": pwm, "adc1_channels": adc_channels, "adc2_channels": adc2_channels, "i2c_addresses": i2c_addresses, "wifi": bool(re.search(r"esp_wifi|WIFI", text)), "esp_now": bool(re.search(r"esp_now|ESP_NOW", text)), "deep_sleep": bool(re.search(r"deep_sleep|RTC_GPIO", text)), "text": text}
