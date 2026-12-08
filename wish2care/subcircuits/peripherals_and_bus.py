from __future__ import annotations
from typing import Any


def peripherals_and_bus() -> dict[str, Any]:
    return {
        "name": "sensor-bus-and-low-voltage-outputs",
        "sensor_slots": [
            {"slot": "ENV1", "catalog_id": "temp_hum_sht30", "i2c_addr": "0x44"},
            {"slot": "ENV2", "catalog_id": "temp_hum_hdc1080", "i2c_addr": "0x40"},
            {"slot": "ENV3", "catalog_id": "env_bme280", "i2c_addr": "0x76"},
        ],
        "bus": {"transceiver": "rs485_sp3485", "connector": "conn_xh_3p", "termination_ohm": 120, "pin_order": ["A", "B", "GND"]},
        "outputs": [
            {"name": "buzzer", "driver": "nmos_ao3400a", "flyback": "diode_1n4148w", "requires_ac_pwm": True},
            {"name": "night_light", "driver": "nmos_ao3400a", "pwm": {"gamma": 2.2}},
            {"name": "vibration", "driver": "nmos_ao3400a", "flyback": "diode_1n4148w"},
        ],
        "service": {"esp32_en": "sw_tactile_smd", "boot": "sw_tactile_smd", "uart": "conn_xh_4p"},
        "leds": ["led_red_0603", "led_green_0603", "led_amber_0603", "led_white_0603"],
    }
