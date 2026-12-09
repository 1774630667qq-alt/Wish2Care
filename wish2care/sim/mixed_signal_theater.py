"""Runtime mixed-signal trace assembled from the real verification engines."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..spice_verifier import verify_circuits


def run_theater(output: str | Path | None = None) -> dict[str, Any]:
    circuits = verify_circuits()
    eolr = circuits["eolr"].get("states_v", {})
    trace = {"schema": "wish2care.theater-trace/v2", "engine": "ngspice-batch", "ok": circuits["ok"], "acts": [
        {"act": 1, "name": "shower-suppression", "alarm_count": 0, "mmwave_power_gate": "ON" if circuits["ok"] else "UNKNOWN"},
        {"act": 2, "name": "fall-blackout-ack", "v3v3_min_v": circuits["ups"].get("v3v3_min_v"), "wifi": "OFF", "esp_now": "ON"},
        {"act": 3, "name": "appliance-unattended", "ct_cutoff_hz": circuits["ct"].get("cutoff_hz")},
        {"act": 4, "name": "eolr", "states_v": eolr},
        {"act": 5, "name": "safety-block", "blocked": ["mains_switch", "gas_valve", "door_lock", "medical_dosing", "camera"]},
    ]}
    if output:
        path = Path(output); path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(trace, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return trace
