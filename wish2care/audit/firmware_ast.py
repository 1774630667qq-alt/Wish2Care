from __future__ import annotations
import re
from pathlib import Path
from typing import Any


def _source_files(root: Path) -> list[Path]:
    if root.is_file():
        return [root]
    return sorted(p for p in root.rglob("*") if p.is_file()
                  and p.suffix.lower() in {".h", ".hpp", ".c", ".cpp"}
                  and not {".pio", ".git", "build"}.intersection(p.relative_to(root).parts))


def _code(text: str) -> str:
    # Keep line numbers stable while ignoring commented calls and log messages.
    return re.sub(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'',
                  lambda m: " " + "\n" * m[0].count("\n"), text, flags=re.S)


def parse_firmware(path: str | Path, *, target: str | None = None) -> dict[str, Any]:
    root = Path(path)
    if target is not None:
        if not re.fullmatch(r"[a-z0-9_]+", target):
            raise ValueError("invalid firmware target")
        src = root / target / "src"
        for required in (src / "main.cpp", src / "board_pins.h",
                         root / "common/care_hal.h", root / "common/hal_esp32.c"):
            if not required.is_file() or not required.stat().st_size:
                raise ValueError(f"missing firmware source: {required.name}")
        sources = _source_files(src) + _source_files(root / "common")
    else:
        sources = _source_files(root)
    # Identical mirrored bodies are one translation input for call-site checks.
    unique = dict.fromkeys(source.read_text(encoding="utf-8") for source in sources)
    text = _code("\n".join(unique))
    if not text.strip():
        raise ValueError("no readable firmware source")
    gpio_writes = []
    gpio_config: dict[str, dict[str, Any]] = {}
    macros = {name: int(value) for name, value in re.findall(r"#define\s+(PIN_[A-Za-z0-9_]+|GPIO_?\d+)\s+(\d+)", text)}
    for match in re.finditer(r"gpio_set_level\s*\(\s*(PIN_[A-Za-z0-9_]+|GPIO_?\d+|\d+)\s*,\s*(\d+)\s*\)", text):
        raw_pin, level = match.groups()
        digits = re.fullmatch(r"(?:GPIO_?)?(\d+)", raw_pin)
        gpio_writes.append({"gpio": int(digits.group(1)) if digits else macros.get(raw_pin, raw_pin), "pin_macro": raw_pin, "level": int(level), "line": text[:match.start()].count("\n") + 1})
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
    # Restrict address extraction to the APIs that carry an I2C slave address.
    # A broad hexadecimal scan incorrectly treated command bytes and CRC
    # constants as addresses (the original SBH-004 false positive).
    address_pattern = r"I2C_(?:ADDR|ADDRESS)_[A-Za-z0-9_]+"
    address_macros = dict(re.findall(
        rf"(?:#define\s+|\b)({address_pattern})(?:\s+|\s*=\s*|\s*\(\s*)(0x[0-9A-Fa-f]{{1,2}}|\d+)[uUlL]*\b", text))
    # A declaration such as hal_i2c_xfer(uint8_t address, ...) in the shared
    # HAL does not put a slave on every board. Calls with dynamic addresses
    # still require pull-ups, even if their address is statically unknown.
    calls = re.findall(r"\b(?:hal_i2c_xfer|i2c_(?:write|read|transfer)|Wire\.beginTransmission)"
                       r"\s*\(\s*([^,()\n]+)(?=\s*[,)])", text)
    calls = [s.strip() for s in calls
             if not re.match(r"(?:const\s+)?(?:u?int\d+_t|unsigned|int|char|byte)\b", s)]
    # Multiple transactions to one device are not distinct slaves. Two named
    # devices assigned the same address are retained as a collision.
    devices = dict(address_macros)
    for token in calls:
        if re.fullmatch(r"(?:0x[0-9A-Fa-f]{1,2}|\d+)[uUlL]*", token):
            value = int(token.rstrip("uUlL"), 0)
            if value not in {int(v, 0) for v in address_macros.values()}:
                devices[str(value)] = str(value)
    i2c_addresses = sorted(f"0x{value:02X}" for value in map(lambda v: int(v, 0), devices.values())
                           if 0 <= value <= 0x7F)
    polarity = []
    for match in re.finditer(r"gpio_get_level\s*\(\s*([^\)]+)\)\s*==\s*(0|1)", text): polarity.append({"pin": match.group(1).strip(), "active_level": int(match.group(2))})
    gpio_levels = [{"pin": match.group(1).strip(), "level": int(match.group(2)), "line": text[:match.start()].count("\n") + 1} for match in re.finditer(r"(?:gpio_set_level|digitalWrite)\s*\(\s*([^,]+),\s*(0|1)\s*\)", text)]
    attenuations = {int(channel): value for channel, value in re.findall(r"ADC\d+_CHANNEL_(\d+).*?ADC_ATTEN_([A-Z0-9_]+)", text)}
    thresholds = [float(value) for value in re.findall(r"(?:threshold|THRESHOLD|ADC_WINDOW)[A-Za-z_]*\s*[=:]\s*([0-9]+(?:\.[0-9]+)?)", text)]
    return {"schema": "wish2care.firmware-ast/v2", "sources": [str(path) for path in sources], "gpio_writes": gpio_writes, "gpio_levels": gpio_levels, "gpio_config": gpio_config, "pin_macros": macros, "polarity_checks": polarity, "pwm": pwm, "pwm_frequencies_hz": pwm_frequencies, "adc1_channels": adc_channels, "adc2_channels": adc2_channels, "adc_attenuation": attenuations, "adc_thresholds_mv": thresholds, "i2c_addresses": i2c_addresses, "i2c_calls": len(calls), "target": target, "wifi": bool(re.search(r"esp_wifi|WIFI|WiFi", text)), "esp_now": bool(re.search(r"esp_now|ESP_NOW", text)), "deep_sleep": bool(re.search(r"deep_sleep|RTC_GPIO", text)), "text": text}
