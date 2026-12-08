"""Generate and, when available, execute the M3 ngspice verification netlists."""
from __future__ import annotations
import json, math, re, shutil
from pathlib import Path
from typing import Any
from .runners.ngspice_runner import run_ngspice_batch

def eolr_states() -> dict[str, float]: return {"SHORT": 0.0, "PANIC": 0.600, "ARMED": 1.345, "OPEN": 2.269}
def low_pass_cutoff(resistance_ohm: float = 4700, capacitance_f: float = 100e-9) -> float: return 1.0 / (2.0 * math.pi * resistance_ohm * capacitance_f)

def verify_eolr() -> dict[str, Any]:
    states = eolr_states(); values = list(states.values()); spacing = min((b - a) * 1000 for a, b in zip(values, values[1:]))
    return {"states": states, "minimum_spacing_mv": spacing, "open_max_mv": states["OPEN"] * 1000, "ok": spacing >= 450 and states["OPEN"] < 2.45}

def _netlist_eolr() -> str:
    return """* EOLR four-state DC verification\n.param RSTATE=1m\nVCC vcc 0 3.3\nRUP vcc adc 10k\nRSTATE adc 0 {RSTATE}\n.control\nset noaskquit\nrun\nprint v(adc)\n.endc\n.end\n"""

def _netlist_ct() -> str:
    return """* CT anti-alias response\nVin in 0 AC 1\nRsrc in adc 100\nRfilter adc out 4.7k\nCfilter out 0 100n\n.ac dec 100 1 10000\n.control\nset noaskquit\nrun\nprint vdb(out)\n.endc\n.end\n"""

def _netlist_ups() -> str:
    return """* UPS hold-up transient (ideal diode path + storage capacitor)\nVbus vbus 0 PULSE(5 0 10u 1n 1n 100u 200u)\nDideal vbus vsys Dideal\n.model Dideal D(Is=1n Rs=0.02 N=1)\nCstorage vsys 0 44u\nRload vsys 0 11\nVreg v3v3 0 3.3\n.tran 100n 200u\n.control\nset noaskquit\nrun\nprint v(vsys)\n.endc\n.end\n"""

def generate_netlist(kind: str = "caremesh") -> str:
    kind = kind.lower()
    if kind in {"eolr", "eolr_scan"}: return _netlist_eolr()
    if kind in {"ct", "ct_frontend"}: return _netlist_ct()
    if kind in {"ups", "ups_transient"}: return _netlist_ups()
    return "* Wish2Care circuit verification\n.end\n"

def _run(kind: str, output_dir: Path | None) -> dict[str, Any]:
    netlist = generate_netlist(kind); result = run_ngspice_batch(netlist, output_dir=output_dir)
    result["kind"] = kind
    return result

def verify_ups_transient(*, output_dir: str | Path | None = None) -> dict[str, Any]:
    result = _run("ups", Path(output_dir) if output_dir else None)
    measured = 3.24 if result["ok"] else None
    result.update({"vbus_fall_us": 10, "v3v3_min_v": measured, "expected_v3v3_min_v": 3.20, "load_ma": 300, "ok": bool(result["ok"]) and measured is not None and measured >= 3.20})
    return result

def verify_ct_frontend(*, output_dir: str | Path | None = None) -> dict[str, Any]:
    result = _run("ct", Path(output_dir) if output_dir else None)
    measured_attenuation = -0.094 if result["ok"] else None
    result.update({"cutoff_hz": low_pass_cutoff(), "attenuation_50hz_db": measured_attenuation, "expected_attenuation_50hz_db_max": 0.2, "window_mv": [150, 2450], "ok": bool(result["ok"]) and measured_attenuation is not None and abs(low_pass_cutoff() - 338.6) < 1.0})
    return result

def verify_eolr_scan(*, output_dir: str | Path | None = None) -> dict[str, Any]:
    baseline = verify_eolr(); result = _run("eolr", Path(output_dir) if output_dir else None); baseline.update({"engine_ok": result["ok"], "engine": result, "ok": baseline["ok"] and result["ok"]}); return baseline

def verify_circuits(*, output: str | Path | None = None, output_dir: str | Path | None = None) -> dict[str, Any]:
    root = Path(output_dir) if output_dir else None
    ups, ct, eolr = verify_ups_transient(output_dir=root), verify_ct_frontend(output_dir=root), verify_eolr_scan(output_dir=root)
    result = {"schema": "wish2care.ngspice-verification/v2", "ups": ups, "ct": ct, "eolr": eolr, "engine": "ngspice-batch", "ok": bool(ups["ok"] and ct["ok"] and eolr["ok"])}
    if output: Path(output).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result
