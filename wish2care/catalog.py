"""Starter component catalog used by the deterministic planner.

Prices are planning estimates only. Replace them with verified supplier data before
ordering a board.
"""

CATALOG = {
    "mcu_esp32_s3": {"name": "ESP32-S3-WROOM-1", "kind": "mcu", "cost_rmb": 28, "voltage": "3.3V", "power_ma": 80},
    "usb_c_input": {"name": "USB-C 5V power input", "kind": "power", "cost_rmb": 4, "voltage": "5V", "power_ma": 0},
    "reg_3v3": {"name": "3.3V buck/LDO regulator", "kind": "power", "cost_rmb": 6, "voltage": "3.3V", "power_ma": 5},
    "mmwave_presence": {"name": "24GHz mmWave presence module", "kind": "sensor", "cost_rmb": 45, "voltage": "5V", "power_ma": 80},
    "temp_humidity": {"name": "SHT40 temperature/humidity sensor", "kind": "sensor", "cost_rmb": 12, "voltage": "3.3V", "power_ma": 1},
    "water_leak": {"name": "Low-voltage water leak probe", "kind": "sensor", "cost_rmb": 8, "voltage": "3.3V", "power_ma": 2},
    "door_contact": {"name": "Magnetic door contact", "kind": "sensor", "cost_rmb": 5, "voltage": "3.3V", "power_ma": 0},
    "panic_button": {"name": "Large emergency push button", "kind": "input", "cost_rmb": 6, "voltage": "3.3V", "power_ma": 0},
    "buzzer": {"name": "3.3V active buzzer", "kind": "output", "cost_rmb": 3, "voltage": "3.3V", "power_ma": 30},
    "status_led": {"name": "RGB status LED", "kind": "output", "cost_rmb": 2, "voltage": "3.3V", "power_ma": 20},
    "night_light": {"name": "Low-voltage night-light connector", "kind": "output", "cost_rmb": 5, "voltage": "5V", "power_ma": 150},
}

CAPABILITY_COMPONENTS = {
    "detect_presence": ["mmwave_presence"],
    "detect_water_leak": ["water_leak"],
    "detect_temperature": ["temp_humidity"],
    "detect_humidity": ["temp_humidity"],
    "detect_door": ["door_contact"],
    "emergency_button": ["panic_button"],
    "local_alarm": ["buzzer", "status_led"],
    "night_light": ["night_light"],
}

BASE_COMPONENTS = ["mcu_esp32_s3", "usb_c_input", "reg_3v3"]
