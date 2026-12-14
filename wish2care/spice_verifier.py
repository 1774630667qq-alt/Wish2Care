"""Real ngspice-backed circuit checks used by the M1-M5 closure evidence."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from .runners.ngspice_runner import run_ngspice_batch


def low_pass_cutoff(resistance_ohm: float = 4700.0, capacitance_f: float = 100e-9) -> float:
    return 1.0 / (2.0 * math.pi * resistance_ohm * capacitance_f)


def _parse_table(stdout: str, columns: list[str]) -> list[dict[str, float]]:
    """Parse ngspice .print tables."""
    rows: list[dict[str, float]] = []
    header_re = re.compile(r"^Index\s+" + r"\s+".join(re.escape(c) for c in columns) + r"\s*$", re.I)
    lines = stdout.replace("\x0c", "\n").splitlines()
    for index, line in enumerate(lines):
        if not header_re.search(line.strip()):
            continue
        for candidate in lines[index + 1 :]:
            match = re.match(r"^\s*(\d+)\s+(.*)$", candidate)
            if not match:
                if rows and candidate.strip().startswith(("Index", "ngspice", "Total", "Reference")):
                    break
                continue
            values: list[float] = []
            for token in match.group(2).split():
                try:
                    values.append(float(token.rstrip(",")))
                except ValueError:
                    continue
            if len(values) >= len(columns):
                rows.append({name: values[pos] for pos, name in enumerate(columns)})
    return rows


def _parse_op(stdout: str, name: str) -> float | None:
    match = re.search(rf"\b{re.escape(name)}\s*=\s*([-+0-9.eE]+)", stdout)
    return float(match.group(1)) if match else None


def _run(kind: str, netlist: str, output_dir: Path | None) -> dict[str, Any]:
    result = run_ngspice_batch(netlist, output_dir=output_dir)
    result["kind"] = kind
    return result


def _netlist_eolr(state_ohm: float) -> str:
    return f"""* EOLR state measured by an operating-point solve
VCC vcc 0 3.3V
RUP vcc adc 10k
RCLAMP adc 0 22k
RSTATE adc 0 {state_ohm:g}
.op
.print op v(adc)
.end
"""


def _netlist_ct(peak_v: float = 0.1) -> str:
    return f"""* Dual-range SCT-013 + MCP6002 behavioral front-end
VREF vref 0 1.32V
Vac ac_in 0 AC 1V
Rac ac_in ac_node 100
Rfilter_ac ac_node n_out 4.7k
Cfilter_ac n_out 0 100n
Rload_ac n_out 0 1Meg
Vct n_in vref SIN(0 {peak_v:g} 50)
Rburden n_in sense 100
Bhi hi_amp 0 V=V(vref)+(V(sense)-V(vref))
Rhi hi_amp ct_hi_out 4.7k
Chi ct_hi_out 0 100n
Rhi_load ct_hi_out 0 1Meg
Blo lo_amp 0 V=V(vref)+7.67*(V(sense)-V(vref))
Rlo lo_amp ct_lo_out 4.7k
Clo ct_lo_out 0 100n
Rlo_load ct_lo_out 0 1Meg
.ac dec 100 1 10000
.print ac frequency vm(n_out) vp(n_out)
.tran 20u 40m
.print tran time v(ct_hi_out) v(ct_lo_out)
.end
"""


def _netlist_ups(*, vbus: str = "5V", vbat: str = "3.7V") -> str:
    return f"""* UPS hold-up with causal SS14/AO3401A OR-ing and ME6211C33 behavior
Vbus vbus 0 PULSE({vbus} 0V 2m 1u 1u 20m 40m)
Vbat vbat 0 {vbat}
D_bus vbus vsys Dsch
.model Dsch D(Is=1n Rs=0.05 N=1)
* AO3401A is represented as a unilateral low-R channel.  The USB rail holds
* its gate high at or above 3.5 V, so the battery path is disabled while USB
* power is present and cannot back-feed the battery.
B_pmos vbat vsys I={{(V(vbus)<3.5) ? max(0,(V(vbat)-V(vsys))/0.055) : 0}}
Cstorage vsys 0 44u
Rbleed vsys 0 1Meg
* ME6211C33 output is causally limited by VSYS and includes dropout and ESR.
B_ldo n_ldo 0 V={{min(3.30,max(0,V(vsys)-0.26))}}
R_ldo_esr n_ldo v3v3 0.05
Cout v3v3 0 22u
Rload v3v3 0 11
* The output load is reflected into the VSYS storage node.
B_isys vsys 0 I={{max(0,V(v3v3)/11)}}
.tran 10u 10m
.print tran time v(vsys) v(v3v3)
.end
"""


def generate_netlist(kind: str = "caremesh") -> str:
    key = kind.lower()
    if key in {"eolr", "eolr_scan"}:
        return _netlist_eolr(10000.0)
    if key in {"ct", "ct_frontend"}:
        return _netlist_ct()
    if key in {"ups", "ups_transient"}:
        return _netlist_ups()
    return "* Wish2Care circuit verification\n.end\n"


def _state_measurements(output_dir: Path | None) -> tuple[dict[str, float], list[dict[str, Any]], bool]:
    states = {"SHORT": 0.01, "PANIC": 2481.2, "ARMED": 10000.0, "OPEN": 100000000.0}
    measured: dict[str, float] = {}
    runs: list[dict[str, Any]] = []
    for name, resistance in states.items():
        result = _run(f"eolr-{name.lower()}", _netlist_eolr(resistance), output_dir)
        table = _parse_table(result.get("stdout", ""), ["v(adc)"]) if result.get("ok") else []
        value = table[0]["v(adc)"] if table else _parse_op(result.get("stdout", ""), "v(adc)")
        runs.append({"state": name, "resistance_ohm": resistance, "run": result, "measured_v": value})
        if value is None:
            return measured, runs, False
        measured[name] = value
    ordered = [measured[name] for name in ("SHORT", "PANIC", "ARMED", "OPEN")]
    spacing = min((b - a) * 1000.0 for a, b in zip(ordered, ordered[1:]))
    return measured, runs, spacing >= 450.0 and measured["OPEN"] < 2.45


def verify_eolr() -> dict[str, Any]:
    return {"states": {}, "minimum_spacing_mv": None, "open_max_v": None, "ok": False}


def verify_eolr_scan(*, output_dir: str | Path | None = None) -> dict[str, Any]:
    measured, runs, ok = _state_measurements(Path(output_dir) if output_dir else None)
    ordered = [measured[name] for name in ("SHORT", "PANIC", "ARMED", "OPEN")]
    spacing = min((b - a) * 1000.0 for a, b in zip(ordered, ordered[1:])) if len(ordered) == 4 else None
    return {"states_v": measured, "minimum_spacing_mv": spacing, "open_max_v": measured.get("OPEN"), "runs": runs, "ok": ok}


def verify_ct_overload() -> dict[str, Any]:
    """A distinct excitation: the low range clips; HI stays inside ADC limits."""
    peak = 1.10
    run = _run("ct-overload", _netlist_ct(peak), None)
    rows = _parse_table(run.get("stdout", ""), ["time", "v(ct_hi_out)", "v(ct_lo_out)"]) if run.get("ok") else []
    ok = (bool(rows) and any(not 0.15 <= r["v(ct_lo_out)"] <= 3.10 for r in rows)
          and all(0.15 <= r["v(ct_hi_out)"] <= 3.10 for r in rows))
    return {"source_peak_v": peak, "rows": rows, "ok": ok}


def verify_ct_frontend(*, output_dir: str | Path | None = None) -> dict[str, Any]:
    result = _run("ct", _netlist_ct(), Path(output_dir) if output_dir else None)
    rows = _parse_table(result.get("stdout", ""), ["frequency", "vm(n_out)", "vp(n_out)"]) if result.get("ok") else []
    if not rows:
        return {"run": result, "rows": [], "ok": False}
    at_50 = min(rows, key=lambda row: abs(row["frequency"] - 50.0))
    reference = rows[0]["vm(n_out)"]
    attenuation = 20.0 * math.log10(max(at_50["vm(n_out)"], 1e-15) / max(reference, 1e-15))
    target = reference / math.sqrt(2.0)
    crossing = min(rows, key=lambda row: abs(row["vm(n_out)"] - target))["frequency"]
    tran_rows = _parse_table(result.get("stdout", ""), ["time", "v(ct_hi_out)", "v(ct_lo_out)"]) if result.get("ok") else []
    hi = [row["v(ct_hi_out)"] for row in tran_rows]
    lo = [row["v(ct_lo_out)"] for row in tran_rows]
    mean_hi = sum(hi) / len(hi) if hi else None
    mean_lo = sum(lo) / len(lo) if lo else None
    pp_hi = max(hi) - min(hi) if hi else None
    pp_lo = max(lo) - min(lo) if lo else None
    waveform_ok = bool(hi and lo and mean_hi is not None and abs(mean_hi - 1.32) <= 0.03 and abs(mean_lo - 1.32) <= 0.03 and 0.15 <= pp_hi <= 2.45 and 0.15 <= pp_lo <= 2.45)
    return {"run": result, "rows": rows, "tran_rows": tran_rows, "frequency_50hz": at_50["frequency"], "gain_50hz": at_50["vm(n_out)"], "attenuation_50hz_db": attenuation, "cutoff_hz": crossing, "expected_cutoff_hz": low_pass_cutoff(), "bias_mean_v": mean_hi, "low_range_bias_mean_v": mean_lo, "high_range_peak_to_peak_v": pp_hi, "low_range_peak_to_peak_v": pp_lo, "ok": abs(attenuation) < 0.25 and abs(crossing - low_pass_cutoff()) < 35.0 and waveform_ok}


def verify_ups_transient(*, output_dir: str | Path | None = None) -> dict[str, Any]:
    result = _run("ups", _netlist_ups(), Path(output_dir) if output_dir else None)
    rows = _parse_table(result.get("stdout", ""), ["time", "v(vsys)", "v(v3v3)"]) if result.get("ok") else []
    values = [row["v(v3v3)"] for row in rows]
    minimum = min(values, default=None)
    maximum = max(values, default=None)
    zero_result = _run("ups-zero-power", _netlist_ups(vbus="0V", vbat="0V"), Path(output_dir) if output_dir else None)
    zero_rows = _parse_table(zero_result.get("stdout", ""), ["time", "v(vsys)", "v(v3v3)"]) if zero_result.get("ok") else []
    zero_values = [row["v(v3v3)"] for row in zero_rows]
    zero_maximum = max(zero_values, default=None)
    return {"run": result, "rows": rows, "zero_power_run": zero_result, "zero_power_rows": zero_rows,
            "v3v3_min_v": minimum, "v3v3_max_v": maximum, "zero_power_v3v3_max_v": zero_maximum,
            "load_ma": 300.0, "ok": minimum is not None and maximum is not None and zero_maximum is not None
            and 3.15 <= minimum <= maximum <= 3.35 and zero_maximum < 0.05}


def verify_circuits(*, output: str | Path | None = None, output_dir: str | Path | None = None) -> dict[str, Any]:
    root = Path(output_dir) if output_dir else None
    result = {"schema": "wish2care.ngspice-verification/v3", "ups": verify_ups_transient(output_dir=root), "ct": verify_ct_frontend(output_dir=root), "eolr": verify_eolr_scan(output_dir=root), "engine": "ngspice-batch", "ok": False}
    result["ok"] = bool(result["ups"]["ok"] and result["ct"]["ok"] and result["eolr"]["ok"])
    if output:
        Path(output).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result
