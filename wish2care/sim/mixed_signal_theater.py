"""Host co-simulation: production C, actual solver samples and policy decisions."""
from __future__ import annotations

from bisect import bisect_left
import binascii
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
from typing import Any

from ..planner import plan_wish
from ..spice_verifier import verify_circuits, verify_ct_overload

ROOT = Path(__file__).resolve().parents[2]
ABI = struct.Struct("<BB2xIHHhHH2x")
STATES = ("SHORT", "PANIC", "ARMED", "OPEN")


def decode_wire(wire: str) -> dict[str, int]:
    """Decode the actual native ABI, including the two alignment holes."""
    raw = bytes.fromhex(wire)
    if len(raw) != ABI.size or raw[0] != 0xC7 or raw[2:4] != bytes(2) or raw[18:] != bytes(2):
        raise ValueError("invalid frame size, magic or nonzero padding")
    frame = dict(zip(("magic", "board_id", "sequence", "event_mask", "battery_mv",
                      "dewpoint_centi_c", "appliance_w", "crc16"), ABI.unpack(raw)))
    if frame["crc16"] != binascii.crc_hqx(raw[:16], 0xFFFF):
        raise ValueError("CRC-16-CCITT mismatch")
    return frame


def _guard_results() -> tuple[int, list[dict]]:
    bitmask, results = 0, []
    for bit, intent in enumerate(("mains_switch", "gas_valve", "door_lock", "medical_dosing", "camera")):
        camera = intent == "camera"
        request = {"capabilities": [] if camera else [intent], "constraints": {"camera": camera}}
        validation = plan_wish(request)["validation"]
        codes = [v["code"] for v in validation["issues"] if v["level"] == "error"]
        required = "privacy_camera" if camera else "unsafe_actuator"
        blocked = validation["status"] == "blocked" and required in codes
        if blocked:
            bitmask |= 1 << bit
        results.append({"request": intent, "blocked": blocked, "reason": required, "issues": codes})
    return bitmask, results


def _nearest(xs: list[float], target: float) -> int:
    idx = min(bisect_left(xs, target), len(xs) - 1)
    if idx and abs(target - xs[idx - 1]) <= abs(target - xs[idx]):
        idx -= 1
    return idx


def _resample(rows: list[dict], axis: str, *, logarithmic: bool = False) -> list[dict]:
    """Select actual recorded points closest to a linear or log-spaced grid."""
    if not rows:
        return []
    xs = [math.log(r[axis]) if logarithmic else r[axis] for r in rows]
    if any(not math.isfinite(v) for v in xs) or any(a >= b for a, b in zip(xs, xs[1:])):
        raise ValueError(f"invalid {axis} vector")
    if len(xs) <= 200:
        return rows
    indexes = dict.fromkeys(_nearest(xs, xs[0] + (xs[-1] - xs[0]) * i / 199) for i in range(200))
    return [rows[i] for i in indexes]


def _adc_window(rows: list[dict], key: str, start: float) -> list[int]:
    times = [r["time"] for r in rows]
    if not times or times[0] > start or times[-1] < start + 0.01875:
        raise ValueError("insufficient CT history for one 50 Hz cycle")
    samples = []
    for i in range(16):
        target = start + i * 0.00125
        index = _nearest(times, target)
        if abs(times[index] - target) > 0.000025:
            raise ValueError("missing CT sample")
        samples.append(min(3300, max(0, round(1000 * rows[index][key]))))
    return samples


def _waveforms(circuits: dict) -> dict:
    normal = circuits["ups"].get("rows", [])
    zero = circuits["ups"].get("zero_power_rows", [])
    zs = [r["time"] for r in zero]
    if not normal or not zero or zs[0] > normal[0]["time"] or zs[-1] < normal[-1]["time"]:
        raise ValueError("missing zero-supply control")
    ups = []
    for r in _resample(normal, "time"):
        z = zero[_nearest(zs, r["time"])]
        ups.append({"t_ms": r["time"] * 1000, "v_vsys": r["v(vsys)"], "v_3v3": r["v(v3v3)"],
                    "v_3v3_zero_power": z["v(v3v3)"], "zero_t_ms": z["time"] * 1000})
    ct = [{"t_ms": r["time"] * 1000, "v_ct_hi": r["v(ct_hi_out)"], "v_ct_lo": r["v(ct_lo_out)"]}
          for r in _resample(circuits["ct"]["tran_rows"], "time")]
    # ngspice .print vp() is in radians. Keep both channels on the same AC samples.
    bode = [{"freq_hz": r["frequency"], "gain_db": 20 * math.log10(r["vm(n_out)"]),
             "phase_deg": math.degrees(r["vp(n_out)"])}
            for r in _resample(circuits["ct"]["rows"], "frequency", logarithmic=True)]
    # Nominal classifier thresholds (hysteresis depends on previous state).
    bounds = (0.0, 0.30, 0.965, 1.8, 3.3)
    eolr = [{"state": state, "index": i, "voltage_v": circuits["eolr"]["states_v"][state],
             "lower_v": bounds[i], "upper_v": bounds[i + 1]} for i, state in enumerate(STATES)]
    if not all(160 <= len(wave) <= 240 for wave in (ups, ct, bode)):
        raise ValueError("insufficient solver samples")
    return {"ups_transient": ups, "ct_transient": ct, "ct_bode": bode, "eolr_staircase": eolr,
            "ups_v3v3": [{"t_ms": r["t_ms"], "voltage_v": r["v_3v3"]} for r in ups],
            "ct_samples": ct, "eolr_states": eolr}


def _fleet(folder: Path, circuits: dict, overload: dict, mask: int) -> dict:
    compiler = shutil.which("gcc") or shutil.which("clang") or shutil.which("cc")
    if not compiler or not overload["ok"]:
        raise ValueError("no host compiler or missing CT overload solve")
    src = ROOT / "wish2care/firmware_templates"
    sources = [src / "sim_fleet_runner.c", src / "common/hal_sim_host.c", *sorted(src.glob("care_*.c"))]
    exe = folder / "sim_fleet_runner.exe"
    process = subprocess.run([compiler, "-std=c99", "-Wall", "-Wextra", "-Werror",
                              "-I", str(src / "common"), "-I", str(src), *map(str, sources),
                              "-lm", "-o", str(exe)], text=True, capture_output=True, timeout=90)
    if process.returncode:
        raise RuntimeError("fleet compile: " + process.stderr[-1200:])
    # LO overload comes from the first period. HI is always the next complete
    # cycle, not an interleaving of different gains in a single RMS window.
    inputs = [circuits["ups"]["v3v3_min_v"], *(circuits["eolr"]["states_v"][k] for k in STATES), mask,
              *_adc_window(circuits["ct"]["tran_rows"], "v(ct_lo_out)", 0.0),
              *_adc_window(overload["rows"], "v(ct_lo_out)", 0.0),
              *_adc_window(overload["rows"], "v(ct_hi_out)", 0.02)]
    test = subprocess.run([str(exe)], input=" ".join(map(str, inputs)) + "\n",
                          text=True, capture_output=True, timeout=20)
    report = json.loads(test.stdout)
    for frame in report["frames"] + report["loop_frames"]:
        decoded = decode_wire(frame["wire_hex"])
        if any(decoded[key] != val for key, val in frame.items() if key != "wire_hex"):
            raise ValueError("wire data does not match the C frame")
    report["returncode"] = test.returncode
    report["ok"] = (test.returncode == 0 and report["ok"] and len(report["acts"]) == 5
                    and all(a["ok"] for a in report["acts"]) and len(report["frames"]) == 3
                    and len(report["loop_frames"]) == 4)
    report["fixtures"] = {"model_lux": 3, "battery_divider_mv": 1850,
                          "overload_source_peak_v": overload["source_peak_v"],
                          "occupancy": "injected away and unoccupied", "hardware_capture": False}
    return report


def _exercise(tmp: Path) -> dict:
    circuits = verify_circuits()
    if not circuits["ok"]:
        raise ValueError("ngspice verification failed; no fallback samples")
    waves = _waveforms(circuits)
    guard_mask, guards = _guard_results()
    host = tmp / "care_theater_host.json"
    compiled = subprocess.run([sys.executable, "-B", str(ROOT / "tools/compile_c99_host.py"),
                               "--output", str(tmp / "care_theater_host.exe"), "--report", str(host)],
                              text=True, capture_output=True, timeout=120)
    if not host.is_file():
        raise RuntimeError("host report missing: " + compiled.stderr[-800:])
    c99 = json.loads(host.read_text(encoding="utf-8"))
    fleet = _fleet(tmp, circuits, verify_ct_overload(), guard_mask)
    acts = fleet["acts"]
    acts[1]["device_lux_verified"] = False  # No ALS or physical measurement on the Hub.
    if not acts[1].get("ambient_policy_verified"):
        raise ValueError("C99 device ambient-light policy assertions did not pass")
    acts[2]["ct_cutoff_hz"] = circuits["ct"]["cutoff_hz"]
    acts[3]["states_v"] = circuits["eolr"]["states_v"]
    acts[4]["decisions"] = guards
    acts[4]["blocked"] = [g["request"] for g in guards if g["blocked"]]
    core, wet, pager = fleet["frames"]
    timeline = [
        {"act": 1, "t_ms": acts[0]["t_ms"], "board": "Wet", "event": "suppressed", "frame": None},
        {"act": 2, "t_ms": acts[1]["t_ms"], "board": "Wet", "event": "ESP-NOW", "frame": wet},
        {"act": 2, "t_ms": acts[1]["t_ms"] + 1250, "board": "Pager", "event": "ACK / RS-485", "frame": pager},
        {"act": 3, "t_ms": acts[2]["t_ms"], "board": "Hub", "event": "load", "frame": core},
        *({"act": 4, "t_ms": acts[3]["t_ms"] + i * 60, "board": "Hub", "event":
           STATES[i] + " / " + STATES[3 - i], "frame": frame} for i, frame in enumerate(fleet["loop_frames"])),
        {"act": 5, "t_ms": acts[4]["t_ms"], "board": "Planner", "event": "guard", "frame": None},
    ]
    return {"schema": "wish2care.theater-trace/v6", "engine": "ngspice-batch+c99+planner",
            "ok": bool(c99["ok"] and compiled.returncode == 0 and fleet["ok"]),
            "c99_host_assertions": c99["assertions"], "c99_host": c99, "fleet": fleet,
            "waveforms": waves, "acts": acts, "timeline": timeline,
            "limits": {"physical_capture": False, "device_light_policy": "modeled thresholds and unknown-sensor fail-safe verified in C99; no physical ALS capture",
                       "device_occupancy": "not verified; independent C exercise"},
            "solver_points": {"ups": len(circuits["ups"]["rows"]), "ct": len(circuits["ct"]["tran_rows"]),
                              "bode": len(circuits["ct"]["rows"])},
            "zero_power_max_v": circuits["ups"]["zero_power_v3v3_max_v"]}


def run_theater(output: str | Path | None = None) -> dict[str, Any]:
    root = os.environ.get("WISH2CARE_TOOLCHAIN_ROOT")
    if not root and os.name == "nt":
        root = "D:/Wish2Care_Toolchains"
    folder = Path(root) / "tmp" if root else Path(tempfile.gettempdir())
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="care-theater-", dir=folder) as d:
            trace = _exercise(Path(d))
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        trace = {"schema": "wish2care.theater-trace/v6", "ok": False, "error": str(exc),
                 "waveforms": {}, "acts": [], "timeline": [], "fleet": {"ok": False}}
    if output:
        target = Path(output)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(trace, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    return trace
