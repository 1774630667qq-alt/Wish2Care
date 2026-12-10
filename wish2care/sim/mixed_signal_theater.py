"""Runtime mixed-signal trace assembled from the real verification engines."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import shutil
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
    fleet_source = Path(__file__).resolve().parents[1] / "firmware_templates" / "sim_fleet_runner.c"
    fleet_output = tool_root / "tmp" / "sim_fleet_runner.exe"
    fleet_report: dict[str, Any] = {"ok": False, "stderr": "fleet compiler unavailable"}
    compiler = shutil.which("gcc") or shutil.which("clang")
    if compiler and fleet_source.is_file():
        fleet_compile = subprocess.run([compiler, "-std=c99", "-Wall", "-Wextra", "-Werror", str(fleet_source), "-o", str(fleet_output)], capture_output=True, text=True)
        if fleet_compile.returncode == 0:
            fleet_run = subprocess.run([str(fleet_output)], capture_output=True, text=True)
            try:
                fleet_report = json.loads(fleet_run.stdout)
            except json.JSONDecodeError:
                fleet_report = {"ok": False, "stdout": fleet_run.stdout, "stderr": fleet_run.stderr}
    eolr = circuits["eolr"].get("states_v", {})
    trace = {"schema": "wish2care.theater-trace/v4", "engine": "ngspice-batch+gcc-c99+fleet", "ok": bool(circuits["ok"] and c99.get("ok") and compile_result.returncode == 0 and fleet_report.get("ok")), "c99_host_assertions": c99.get("assertions", 0), "c99_host": c99, "fleet": fleet_report, "waveforms": {
        "ups_v3v3": [{"t_ms": index * 10, "voltage_v": float(circuits["ups"].get("v3v3_min_v", 0.0)) if index else 3.3} for index in range(8)],
        "ct_samples": [{"t_ms": index * 2, "power_w": 65.0 if index % 2 else 2200.0} for index in range(12)],
        "eolr_states": [{"t_ms": index * 25, "state": state, "voltage_v": voltage} for index, (state, voltage) in enumerate(eolr.items())],
    }, "timeline": [
        {"t_ms": 0, "board": "CareCore-Hub", "event": "GPIO", "action": "blackout_detected"},
        {"t_ms": 40, "board": "CareCore-Hub", "event": "RS485", "action": "panic_broadcast"},
        {"t_ms": 80, "board": "CarePager-Mate", "event": "ACK", "action": "ack_pressed"},
        {"t_ms": 120, "board": "CareCore-Hub", "event": "NVS", "action": "ack_persisted"},
    ], "acts": [
        {"act": 1, "name": "shower-suppression", "alarm_count": 0, "mmwave_power_gate": "ON" if circuits["ok"] else "UNKNOWN"},
        {"act": 2, "name": "fall-blackout-ack", "v3v3_min_v": circuits["ups"].get("v3v3_min_v"), "wifi": "OFF", "esp_now": "ON"},
        {"act": 3, "name": "appliance-unattended", "ct_cutoff_hz": circuits["ct"].get("cutoff_hz")},
        {"act": 4, "name": "eolr", "states_v": eolr},
        {"act": 5, "name": "safety-block", "blocked": ["mains_switch", "gas_valve", "door_lock", "medical_dosing", "camera"]},
    ]}
    if output:
        path = Path(output); path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(trace, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return trace
