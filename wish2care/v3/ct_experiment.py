"""E3: replay one PCB1 CT/EOLR transient through both C acquisition modes."""
from __future__ import annotations

from .cosim_bridge import Host
from .physics_extractor import Circuit
from .sense_model import sense_trace


_STEP_US = 1_250
_TICK_US = 10_000
_SAMPLES = 16
_WINDOW_US = _SAMPLES * _STEP_US
_PAIR_US = 2 * _WINDOW_US
_STOP_US = 4 * _PAIR_US
_PANIC_US = 2_000
_WATTS = 2_200.0
_EVENT = 2  # CARE_V3_EVENT, decoded by the host using care_v3_decode


def _replay(host: Host, adc: dict[str, list[int]], mode: str, *, calibrated: bool) -> list[dict]:
    """The loop ADC is read before ct_window. Outputs follow the last callback."""
    host.reset(eolr=True, ct=mode, calibrated=calibrated)
    timeline = []
    now = 0
    synchronous = mode == "sync"
    last_start = _STOP_US - _PAIR_US if synchronous else _STOP_US
    while now <= last_start:
        i = now // _STEP_US
        if not synchronous:
            # Half-open on the left: (0, 20 ms] is the first full window.
            # The C sampler owns range selection, accumulation and publication.
            if now:
                host.sample(now, adc["lo"][i], adc["hi"][i])
            if now % _TICK_US:
                now += _STEP_US
                continue
        eolr_mv = adc["eolr"][i]
        if synchronous:
            # The HAL can consume the second span only if C calls it again.
            # Both spans are private to this call until the virtual CPU returns.
            start = i + 1
            mid = start + _SAMPLES
            result = host.tick(now, eolr_mv=eolr_mv, lo=adc["lo"][start:mid],
                               hi=adc["hi"][mid:mid + _SAMPLES])
        else:
            result = host.tick(now, eolr_mv=eolr_mv)
        available = now + result["blocked_us"]
        result.update(sample_us=now, eolr_mv=eolr_mv, available_us=available)
        timeline.append(result)
        # Missed periodic releases coalesce. Never run catch-up safety ticks
        # against samples from when the processor was inside a blocking call.
        now = max(available, now + (_TICK_US if synchronous else _STEP_US))
    return timeline


def _measure(timeline: list[dict], panic_bit: int, *, synchronous: bool, calibrated: bool) -> dict:
    confirmed = next((r for r in timeline if r["confirmed"] and r["state"] == "CARE_V3_PANIC"
                      and r["stable_frames"] == 3), None)
    # The risk alert can raise an earlier EVENT. Only the decoded PANIC bit
    # proves that the corresponding safety observation reached the wire.
    emitted = next((r for r in timeline if r["frame_kind"] == _EVENT
                    and r["frame_events"] & panic_bit and r["frame_hex"]), None)
    confirmation = confirmed["sample_us"] - _PANIC_US if confirmed else None
    event = emitted["available_us"] - _PANIC_US if emitted else None
    last = timeline[-1]
    error_pct = 100 * abs(last["watts"] - _WATTS) / _WATTS
    windows = [r for r in timeline if r["available_us"] % _PAIR_US == 0 and r["available_us"]]
    timing_ok = (confirmed is not None and emitted is confirmed and emitted["alarm"]
                 and [r["stable_frames"] for r in timeline[1:4]] == [1, 2, 3]
                 and all(r["blocked_us"] == (_PAIR_US if synchronous else 0) for r in timeline)
                 and (confirmation >= 80_000 if synchronous else 0 <= confirmation <= event <= 30_000))
    if not synchronous:
        timing_ok = (timing_ok and emitted["ct_pending_high"] and 0 < emitted["sample_count"] < _SAMPLES)
    ct_ok = (len(windows) == _STOP_US // _PAIR_US
             and not any(r["ct_valid"] for r in timeline if r["available_us"] < _PAIR_US)
             and windows[0]["risk_windows"] == 1 and not windows[0]["persistent_load_risk"]
             and all(r["risk_windows"] == 2 and r["persistent_load_risk"] for r in windows[1:])
             and all(r["ct_valid"] and r["ct_high"] and 1 < r["peak_factor"] < 2.1 for r in windows))
    return {
        "ok": timing_ok and ct_ok and (not calibrated or error_pct <= 5.0),
        "calibrated": calibrated, "confirmation_latency_us": confirmation, "event_latency_us": event,
        "watts": last["watts"], "error_pct": error_pct, "rms_mv": last["rms_mv"],
        "peak_factor": last["peak_factor"], "risk_windows": last["risk_windows"], "timeline": timeline,
    }


def run_e3(hub: Circuit, host: Host, *, decks: dict[str, str] | None = None) -> dict:
    """Drive independent C nodes from one ngspice solve of the passive inputs."""
    trace = sense_trace(hub, stop_us=_STOP_US, loops=[(0, "ARMED"), (_PANIC_US, "PANIC")], watts=_WATTS)
    if decks is not None:
        decks["E3-ct-panic.cir"] = trace.deck
    # No firmware output drives these inputs. Quantize once at the HAL boundary
    # and retain the shared sample grid, including the pre-button DC point.
    adc: dict[str, list[int]] = {name: [] for name in ("lo", "hi", "vref", "eolr")}
    for time_us in range(0, _STOP_US + 1, _STEP_US):
        point = trace.at(time_us)
        for name, values in adc.items():
            values.append(round(1_000 * point[name]))

    def run(mode: str, calibrated: bool) -> dict:
        rows = _replay(host, adc, mode, calibrated=calibrated)
        return _measure(rows, host.loop_events["PANIC"], synchronous=mode == "sync", calibrated=calibrated)

    raw = run("sync", False)
    sync = run("sync", True)
    interleaved = run("async", True)
    lo_min, lo_max = min(adc["lo"]), max(adc["lo"])
    hi_min, hi_max = min(adc["hi"]), max(adc["hi"])
    vref_min, vref_max = min(adc["vref"]), max(adc["vref"])
    clipped = lo_min < 150 and lo_max > 2_450
    in_range = 150 <= hi_min and hi_max <= 2_450
    async_by_time = {row["available_us"]: row for row in interleaved["timeline"]}
    same_ct = all(row[key] == async_by_time[row["available_us"]][key]
                  for row in sync["timeline"] for key in ("watts", "rms_mv", "peak_factor", "risk_windows"))
    return {
        "ok": (clipped and in_range and raw["ok"] and sync["ok"] and interleaved["ok"]
               and same_ct and sync["error_pct"] < raw["error_pct"]),
        "same_ct_results": same_ct,
        "stimulus_w": _WATTS, "panic_us": _PANIC_US, "sample_step_us": _STEP_US,
        "safety_tick_us": _TICK_US, "window_us": _WINDOW_US, "adc_mv": adc,
        "lo_min_mv": lo_min, "lo_max_mv": lo_max, "hi_min_mv": hi_min, "hi_max_mv": hi_max,
        "lo_clipped": clipped, "hi_in_range": in_range,
        "vref_min_mv": vref_min, "vref_max_mv": vref_max, "vref_pp_mv": vref_max - vref_min,
        "raw": raw, "sync": sync, "async": interleaved,
    }
