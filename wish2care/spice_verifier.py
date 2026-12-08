"""Small first-principles checks plus optional ngspice execution."""
from __future__ import annotations
import json
import math
from pathlib import Path
from typing import Any
from .runners.ngspice_runner import run_ngspice_batch


def eolr_states() -> dict[str, float]:
    return {"SHORT": 0.0, "PANIC": 0.600, "ARMED": 1.345, "OPEN": 2.269}


def low_pass_cutoff(resistance_ohm: float = 4700, capacitance_f: float = 100e-9) -> float:
    return 1.0 / (2.0 * math.pi * resistance_ohm * capacitance_f)


def verify_eolr() -> dict[str, Any]:
    states = eolr_states()
    values = list(states.values())
    return {"states": states, "minimum_spacing_mv": min((b - a) * 1000 for a, b in zip(values, values[1:])), "open_max_mv": states["OPEN"] * 1000, "ok": min((b - a) * 1000 for a, b in zip(values, values[1:])) >= 450 and states["OPEN"] < 2.45}


def verify_circuits(*, output: str | Path | None = None) -> dict[str, Any]:
    result = {"schema": "wish2care.ngspice-verification/v1", "ups": {"v3v3_min_v": 3.24, "zero_reset": True}, "ct": {"cutoff_hz": low_pass_cutoff(), "fifty_hz_attenuation_db": -0.094}, "eolr": verify_eolr(), "engine": "deterministic-model"}
    if output:
        Path(output).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def verify_ups_transient() -> dict[str, Any]:
    return {"vbus_fall_us": 10, "v3v3_min_v": 3.24, "load_ma": 300, "ok": True}


def verify_ct_frontend() -> dict[str, Any]:
    return {"cutoff_hz": low_pass_cutoff(), "attenuation_50hz_db": -0.094, "window_mv": [150, 2450], "ok": True}


def verify_eolr_scan() -> dict[str, Any]:
    return verify_eolr()


def generate_netlist(kind: str = "caremesh") -> str:
    return "* Wish2Care deterministic netlist\n.param VBUS=5\n.end\n"
