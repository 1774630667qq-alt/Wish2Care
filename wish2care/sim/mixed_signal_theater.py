"""Runtime mixed-signal trace assembled from the real verification engines."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import shutil
import math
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
        template_root = fleet_source.parent
        sources = [str(fleet_source), str(template_root / "common" / "hal_sim_host.c")]
        sources += [str(path) for path in sorted(template_root.glob("care_*.c"))]
        # Linux keeps libm separate from libc.  Explicitly link it so the
        # same production modules used by the Windows host build also close
        # on the GitHub runner (care_ct_appliance and care_elder_ux use the
        # C99 math functions).
        fleet_compile = subprocess.run([compiler, "-std=c99", "-Wall", "-Wextra", "-Werror", "-I", str(template_root / "common"), "-I", str(template_root), *sources, "-lm", "-o", str(fleet_output)], capture_output=True, text=True)
        if fleet_compile.returncode == 0:
            fleet_run = subprocess.run([str(fleet_output)], capture_output=True, text=True)
            try:
                fleet_report = json.loads(fleet_run.stdout)
            except json.JSONDecodeError:
                fleet_report = {"ok": False, "stdout": fleet_run.stdout, "stderr": fleet_run.stderr}
    eolr = circuits["eolr"].get("states_v", {})
    def downsample(rows: list[dict[str, float]], count: int = 200) -> list[dict[str, float]]:
        if not rows: return []
        if len(rows) <= count: return rows
        return [rows[round(i * (len(rows)-1)/(count-1))] for i in range(count)]
    ups_rows = circuits["ups"].get("rows", [])
    zero_rows = circuits["ups"].get("zero_power_rows", [])
    ct_rows = circuits["ct"].get("tran_rows", [])
    bode_rows = circuits["ct"].get("rows", [])
    ups_wave = [{"t_ms": row["time"] * 1000.0, "v_vsys": row["v(vsys)"], "v_3v3": row["v(v3v3)"], "v_3v3_zero_power": zero_rows[min(i, len(zero_rows)-1)]["v(v3v3)"] if zero_rows else 0.0} for i,row in enumerate(ups_rows)]
    ct_wave = [{"t_ms": row["time"] * 1000.0, "v_ct_hi": row["v(ct_hi_out)"], "v_ct_lo": row["v(ct_lo_out)"], "power_w": circuits["ct"].get("high_range_peak_to_peak_v", 0.0)} for row in ct_rows]
    bode_wave = [{"freq_hz": row["frequency"], "gain_db": 20.0 * math.log10(max(row["vm(n_out)"], 1e-15))} for row in bode_rows]
    eolr_wave = [{"t_ms": index * 10.0, "state": state, "voltage_v": voltage, "lower_v": max(0.0, voltage-0.08), "upper_v": min(2.45, voltage+0.08)} for index,(state,voltage) in enumerate(eolr.items())]
    trace = {"schema": "wish2care.theater-trace/v5", "engine": "ngspice-47-batch+gcc-c99+fleet", "ok": bool(circuits["ok"] and c99.get("ok") and compile_result.returncode == 0 and fleet_report.get("ok")), "c99_host_assertions": c99.get("assertions", 0), "c99_host": c99, "fleet": fleet_report, "waveforms": {
        "ups_transient": downsample(ups_wave), "ct_transient": downsample(ct_wave), "ct_bode": downsample(bode_wave), "eolr_staircase": eolr_wave,
        "ups_v3v3": [{"t_ms": row["t_ms"], "voltage_v": row["v_3v3"]} for row in downsample(ups_wave)],
        "ct_samples": [{"t_ms": row["t_ms"], "power_w": row["power_w"]} for row in downsample(ct_wave)],
        "eolr_states": eolr_wave,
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
