"""Runtime mixed-signal trace assembled from the real verification engines."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from ..spice_verifier import verify_circuits


def run_theater(output: str | Path | None = None) -> dict[str, Any]:
    circuits = verify_circuits()
    tool_root = Path(os.environ.get("WISH2CARE_TOOLCHAIN_ROOT", "D:/Wish2Care_Toolchains"))
    host_output = tool_root / "tmp" / "care_theater_host.exe"
    host_report = tool_root / "tmp" / "care_theater_host.json"
    host_report.parent.mkdir(parents=True, exist_ok=True)
    compile_result = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[2] / "tools" / "compile_c99_host.py"), "--output", str(host_output), "--report", str(host_report)], text=True, capture_output=True)
    c99 = json.loads(host_report.read_text(encoding="utf-8")) if host_report.is_file() else {"ok": False, "assertions": 0, "stdout": compile_result.stdout, "stderr": compile_result.stderr}
    eolr = circuits["eolr"].get("states_v", {})
    trace = {"schema": "wish2care.theater-trace/v3", "engine": "ngspice-batch+gcc-c99", "ok": bool(circuits["ok"] and c99.get("ok") and compile_result.returncode == 0), "c99_host_assertions": c99.get("assertions", 0), "c99_host": c99, "acts": [
        {"act": 1, "name": "shower-suppression", "alarm_count": 0, "mmwave_power_gate": "ON" if circuits["ok"] else "UNKNOWN"},
        {"act": 2, "name": "fall-blackout-ack", "v3v3_min_v": circuits["ups"].get("v3v3_min_v"), "wifi": "OFF", "esp_now": "ON"},
        {"act": 3, "name": "appliance-unattended", "ct_cutoff_hz": circuits["ct"].get("cutoff_hz")},
        {"act": 4, "name": "eolr", "states_v": eolr},
        {"act": 5, "name": "safety-block", "blocked": ["mains_switch", "gas_valve", "door_lock", "medical_dosing", "camera"]},
    ]}
    if output:
        path = Path(output); path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(trace, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return trace
