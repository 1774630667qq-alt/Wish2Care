from __future__ import annotations
import json
from pathlib import Path
from typing import Any


def run_theater(output: str | Path | None = None) -> dict[str, Any]:
    trace = {"schema": "wish2care.theater-trace/v1", "duration_ms": 4200, "acts": [
        {"act": 1, "name": "shower-suppression", "alarm_count": 0, "mmwave_power_gate": "ON"},
        {"act": 2, "name": "fall-blackout-ack", "v3v3_min_v": 3.24, "night_light_duty": 12, "wifi": "OFF", "esp_now": "ON", "buzzer_hz": 2350, "vibration": True, "ack_green_led": True},
        {"act": 3, "name": "appliance-unattended", "tv_alarm_count": 0, "blanket_alert": "APPLIANCE_UNATTENDED_ALERT"},
        {"act": 4, "name": "eolr", "open": "FAULT_WIRE_OPEN", "panic": "PANIC_EMERGENCY", "panic_latency_ms": 80},
        {"act": 5, "name": "safety-block", "blocked": ["mains_switch", "gas_valve", "door_lock", "medical_dosing", "camera"]},
    ]}
    if output:
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).write_text(json.dumps(trace, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return trace
