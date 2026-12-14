"""NGSPICE-Q1: compare a continuous UPS transient with independent UIC restarts."""
from __future__ import annotations

from bisect import bisect_left
from itertools import pairwise
import math
import os
from pathlib import Path
import platform
import re
from tempfile import TemporaryDirectory
from typing import Any, NamedTuple

from ..runners.ngspice_runner import run_ngspice_batch
from ..toolchain import toolchain_root


_STOP_US = 50_000
_SWITCH_US = 25_000
_PERIOD_US = 1_000
_DUTY_PERMILLE = 120
_PLANS = {
    "three": (25_000, 40_000),
    "five": (2_000, 15_000, 25_000, 39_000),
    "three_shifted": (24_905, 40_060),
    "five_shifted": (2_347, 16_720, 25_001, 39_810),
}
_LIMITS = {"max_3v3_error_mv": 2.0, "storage_error_pct": 1.0,
           "load_error_pct": 1.0, "max_sample_offset_us": 25.0}


class _Point(NamedTuple):
    us: float
    storage_v: float
    rail_v: float
    storage_a: float
    load_a: float
    pwm: float


def _pwl(events: list[tuple[int, float]], start: int, stop: int) -> str:
    """Clip an absolute-time stimulus, including cuts inside a linear edge."""
    def at(t: int) -> float:
        for (a, va), (b, vb) in pairwise(events):
            if t <= b:
                return va + (vb - va) * (t - a) / (b - a)
        return events[-1][1]

    points = [(start, at(start)), *((t, v) for t, v in events if start < t < stop), (stop, at(stop))]
    return "PWL(" + "\n+ ".join(f"{t-start}u {v:.17g}" for t, v in points) + ")"


def _netlist(start: int, stop: int, state: _Point, supply: float) -> str:
    bus = [(0, 0), (4_000, supply), (24_900, supply), (24_910, 0)]
    peripheral = [(0, 0), (_SWITCH_US, 0), (_SWITCH_US + 2, 1)]
    guide = [(0, 0)]
    width = _PERIOD_US * _DUTY_PERMILLE // 1000
    for t in range(_SWITCH_US, _STOP_US, _PERIOD_US):
        guide.extend(((t, 0), (t + 2, 1), (t + width, 1), (t + width + 2, 0)))
    # A series pass current (including dropout and output resistance) also
    # drains the reservoir. Both capacitor voltages are independent states.
    return f"""* NGSPICE-Q1: USB loss, peripheral switch and PWM guide lamp
Vusb usb 0 {_pwl(bus, start, stop)}
Vper per 0 {_pwl(peripheral, start, stop)}
Vpwm pwm 0 {_pwl(guide, start, stop)}
Bcharge usb vsys I={{max(0,(v(usb)-v(vsys))/1.5)}}
Resr vsys sense 0.06
Vstorage sense store 0
Cstorage store 0 680u
Bldo vsys rail I={{max(0,(min(3.3,v(vsys)-0.26)-v(rail))/0.12)}}
Cout rail 0 22u
Vload rail load 0
Rbase load 0 82
Bper load 0 I={{v(load)*((1-v(per))/330+v(per)/100)}}
Bguide load 0 I={{v(load)*v(pwm)/33}}
.ic v(store)={state.storage_v:.17g} v(rail)={state.rail_v:.17g}
.options reltol=1e-6
.tran 8u {stop-start}u 0 8u uic
.control
version
set numdgt=15
set wr_singlescale
run
wrdata trace.dat v(store) v(rail) i(vstorage) i(vload) v(pwm)
quit
.endc
.end
"""


def _simulate(directory: Path, executable: str, cuts: tuple[int, ...], supply: float) -> tuple[list[_Point], dict[str, Any]]:
    # With the input ramp starting at zero, both capacitor voltages and both
    # branch currents are zero at t=0. UIC emits its first row at t>0.
    trace = [_Point(0, 0, 0, 0, 0, 0)]
    segments = []
    data = directory / "trace.dat"
    start = 0
    for stop in (*cuts, _STOP_US):
        state = trace[-1]
        result = run_ngspice_batch(_netlist(start, stop, state, supply),
                                   output_dir=directory, executable=executable)
        if not result["ok"] or not data.is_file():
            raise RuntimeError(f"ngspice {start}..{stop} us: {result['stderr']} {result['stdout'][-500:]}")
        count = len(trace)
        with data.open(encoding="ascii") as rows:
            for row in rows:
                seconds, store, rail, storage_a, load_a, pwm = map(float, row.split())
                point = _Point(start + seconds * 1e6, store, rail, storage_a, load_a, pwm)
                if not all(map(math.isfinite, point)) or not 0 < point.us - trace[-1].us <= 8.001:
                    raise ValueError(f"Invalid ngspice transient at {point.us} us")
                trace.append(point)
        data.unlink()
        end = trace[-1]
        if not math.isclose(end.us, stop, abs_tol=1e-6):
            raise ValueError(f"ngspice transient ended at {end.us} us, expected {stop} us")
        segments.append({"start_us": start, "stop_us": stop, "samples": len(trace) - count,
                         "ic_storage_v": state.storage_v, "ic_3v3_v": state.rail_v,
                         "end_storage_v": end.storage_v, "end_3v3_v": end.rail_v})
        start = stop

    # Integrate actual branch currents over the adaptive time base. Absolute
    # storage throughput counts both charging and hold-up discharge, without
    # cancellation. A*us gives microcoulombs.
    storage_uc = load_uc = pwm_us = 0.0
    for a, b in pairwise(trace):
        half_dt = (b.us - a.us) / 2
        storage_uc += half_dt * (abs(a.storage_a) + abs(b.storage_a))
        load_uc += half_dt * (a.load_a + b.load_a)
        pwm_us += half_dt * (a.pwm + b.pwm)
    duty = pwm_us * 1000 / (_STOP_US - _SWITCH_US)
    if not math.isclose(duty, _DUTY_PERMILLE, abs_tol=0.01):
        raise ValueError(f"PWM duty measured {duty} per mille")
    version = re.search(r"ngspice-\d+\S*", result["stdout"])
    return trace, {"segments": segments, "storage_uc": storage_uc, "load_uc": load_uc,
                   "measured_duty_permille": duty,
                   "simulator": version.group() if version else Path(executable).name}


def _compare(reference: list[_Point], candidate: list[_Point]) -> dict[str, float]:
    """Compare both adaptive grids, retaining raw timing offsets before interpolation."""
    max_mv = max_us = peak_us = 0.0
    for samples, grid in ((reference, candidate), (candidate, reference)):
        index = 1
        for point in samples:
            while index < len(grid) - 1 and grid[index].us < point.us:
                index += 1
            left, right = grid[index - 1], grid[index]
            dt = point.us - left.us
            max_us = max(max_us, min(abs(dt), abs(right.us - point.us)))
            rail = left.rail_v + (right.rail_v - left.rail_v) * dt / (right.us - left.us)
            error_mv = abs(point.rail_v - rail) * 1000
            if error_mv > max_mv:
                max_mv, peak_us = error_mv, point.us
    return {"max_3v3_error_mv": max_mv, "peak_error_at_us": peak_us, "max_sample_offset_us": max_us}


def relay_qualification() -> dict[str, Any]:
    """Run the real CLI. Missing tools, truncated solves and invalid traces fail closed."""
    report: dict[str, Any] = {"ok": False, "qualification": "NGSPICE-Q1", "platform": platform.system(),
                              "limits": dict(_LIMITS), "switch_us": _SWITCH_US,
                              "guide_duty_permille": _DUTY_PERMILLE}
    root = toolchain_root()
    executable = "ngspice"
    if os.name == "nt":
        executable = str(next((root / "ngspice").rglob("ngspice_con.exe"), "ngspice_con.exe"))
    tmp = root / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    try:
        with TemporaryDirectory(prefix="ngspice-q1-", dir=tmp.resolve()) as work:
            directory = Path(work)
            reference, continuous = _simulate(directory, executable, (), 5.0)
            report["continuous"] = continuous
            checkpoints = {}
            for t in (4_000, 24_900, 25_000, 25_060, 25_200, 40_060, _STOP_US):
                i = bisect_left(reference, t, key=lambda p: p.us)
                point = min(reference[i-1:i+1], key=lambda p: abs(p.us - t))
                checkpoints[str(t)] = point._asdict()
            continuous["samples_us"] = checkpoints
            before, lamp, after = (checkpoints[t] for t in ("24900", "25060", "25200"))
            if not (continuous["storage_uc"] > 0 and continuous["load_uc"] > 0
                    and before["rail_v"] > 3.2 > reference[-1].rail_v > 0
                    and lamp["load_a"] > after["load_a"] > before["load_a"] > 0
                    and lamp["storage_a"] < 0):
                raise ValueError("Missing regulation, discharge or load transition in powered transient")
            cases = []
            for name, cuts in _PLANS.items():
                trace, case = _simulate(directory, executable, cuts, 5.0)
                case["name"] = name
                case.update(_compare(reference, trace))
                for branch in ("storage", "load"):
                    key = branch + "_uc"
                    case[branch + "_error_pct"] = abs(case[key] / continuous[key] - 1) * 100
                case["ok"] = all(case[key] <= limit for key, limit in _LIMITS.items())
                cases.append(case)
            report["cases"] = cases
            report.update({key: max(case[key] for case in cases) for key in _LIMITS})
            zero, control = _simulate(directory, executable, _PLANS["three_shifted"], 0.0)
            control["max_abs_3v3_v"] = max(abs(point.rail_v) for point in zero)
            control["ok"] = control["max_abs_3v3_v"] == control["load_uc"] == control["storage_uc"] == 0.0
            report["zero_power"] = control
            report["ok"] = all(case["ok"] for case in cases) and control["ok"]
    except (OSError, RuntimeError, ValueError) as exc:
        report["error"] = str(exc)
    return report
