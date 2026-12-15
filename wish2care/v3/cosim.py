"""Virtual µs clock for a compiled controller and the extracted D1 power network."""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass, field
from itertools import pairwise
from math import fsum

from .cosim_bridge import Host
from .physics_extractor import Circuit, Blocked
from .power_model import power_segment

# The ramp is deliberately between ADC ticks. The second cell is independent:
# a bench harness routes the controller's enable output to the Wet gate.
VBUS = [(0, 0.), (500, 5.), (2825, 5.), (2925, 0.)]
_STOP = 5000
# End the CPU observation at the first tick after the falling edge. Continue
# the instrument trace with its last command held, including below 3 V.
_SAMPLES = range(1000, 4000, 1000)
_SUPPLIES = dict(vbus=VBUS, battery_v=3.0, wet_battery_v=3.8)
_OFF = dict(time_us=0, duty_permille=0, buzzer=False, radar_gate=False, battery_gate=False, battery_pulse=False)


@dataclass
class _Wave:
    us: list[float] = field(default_factory=list)
    vsys: list[float] = field(default_factory=list)
    rail: list[float] = field(default_factory=list)
    load_a: list[float] = field(default_factory=list)
    storage_a: list[float] = field(default_factory=list)
    radar_a: list[float] = field(default_factory=list)
    reverse_a: list[float] = field(default_factory=list)

    def extend(self, trace):
        # UIC returns samples in (start, stop].
        if self.us and trace.us[0] <= self.us[-1]:
            raise Blocked('overlapping_intervals', time_us=trace.us[0])
        for key in vars(self):
            getattr(self, key).extend(getattr(trace, key))

    def at(self, t, key):
        values = getattr(self, key)
        j = bisect_left(self.us, t)
        if j == 0 or j == len(self.us):
            return values[0 if j == 0 else -1]
        fraction = (t - self.us[j - 1]) / (self.us[j] - self.us[j - 1])
        return values[j - 1] + fraction * (values[j] - values[j - 1])

    def charge(self, key, since=0):
        # Trapezoids on the actual adaptive grid, A·µs = µC. Absolute
        # storage throughput avoids cancellation between charge and discharge.
        values = getattr(self, key)
        start = bisect_left(self.us, since)
        return fsum((self.us[i] - self.us[i-1]) * (abs(values[i]) + abs(values[i-1])) * .5
                    for i in range(start + 1, len(self.us)))

    def metrics(self):
        return {'storage_uc': self.charge('storage_a'), 'load_uc': self.charge('load_a'), 'samples': len(self.us)}

    def after(self, detect):
        start = bisect_left(self.us, detect - 1e-6)
        if self.rail[start] < 3:
            raise Blocked('brownout_before_detection', time_us=detect, rail_v=self.rail[start])
        crossing = next((i for i in range(start + 1, len(self.us)) if self.rail[i] < 3.), None)
        if crossing is None:
            raise Blocked('hold_up_not_observed', time_us=self.us[-1], rail_v=self.rail[-1])
        a, b = crossing - 1, crossing
        duration = self.us[a] - detect + (self.us[b] - self.us[a]) * (self.rail[a] - 3) / (self.rail[a] - self.rail[b])
        return dict(hold_us=duration, load_uc=self.charge('load_a', detect - 1e-6),
                    radar_uc=self.charge('radar_a', detect - 1e-6),
                    storage_uc=self.charge('storage_a', detect - 1e-6))


def _difference(a, b, *, through=None):
    """Check the union of both piecewise-linear grids, also before any interpolation."""
    rail = vsys = offset = 0.
    for x, y in ((a, b), (b, a)):
        for i, t in enumerate(x.us):
            if through is not None and t > through + 1e-6:
                break
            j = min(bisect_left(y.us, t), len(y.us) - 1)
            offset = max(offset, min(abs(y.us[j] - t), abs(y.us[max(0, j-1)] - t)))
            rail = max(rail, abs(x.rail[i] - y.at(t, 'rail')))
            vsys = max(vsys, abs(x.vsys[i] - y.at(t, 'vsys')))
    return dict(max_3v3_error_mv=rail * 1000, max_vsys_error_mv=vsys * 1000, max_sample_offset_us=offset)


def _feedback(hub, wet, host, override, decks):
    host.reset(power=True)
    wave = _Wave()
    commands = [_OFF]
    segments = []
    state = None
    events = sorted({t for t, _ in VBUS} | set(_SAMPLES) | {_STOP})
    for start, stop in pairwise(events):
        trace = power_segment(hub, wet, start, stop, commands, initial=state, **_SUPPLIES)
        wave.extend(trace)
        if abs(wave.us[-1] - stop) > 1e-6:
            raise Blocked('incomplete_transient', expected_us=stop, actual_us=wave.us[-1])
        segments.append(dict(start_us=start, stop_us=stop, initial=state, final=trace.final,
                             rail_v=trace.rail[-1], vsys_v=trace.vsys[-1], sense_v=trace.sense[-1],
                             wet_v=trace.wet_rail[-1], samples=len(trace.us)))
        if decks is not None:
            decks[f'E2-{override if override is not None else "closed"}-{start}.cir'] = trace.deck
        state = trace.final
        if stop in _SAMPLES:
            adc = dict(vbus_mv=round(trace.sense[-1] * 1000), battery_mv=round(trace.battery[-1] * 1000))
            output = host.tick(stop, **adc)
            # Intervention only at the actuator. Leave the controller, ADC,
            # topology, initial state and all exogenous waveforms untouched.
            command = dict(output, time_us=stop, **adc, requested_permille=output['duty_permille'])
            if override is not None and output['peripherals_shed']:
                command['duty_permille'] = override
            commands.append(command)
    return wave, commands, segments


def _replay(hub, wet, closed, commands, decks):
    replay = power_segment(hub, wet, 0, _STOP, commands, **_SUPPLIES)
    if decks is not None:
        decks['E2-continuous.cir'] = replay.deck
    continuous = _Wave()
    continuous.extend(replay)
    result = _difference(closed, continuous)
    result.update(segmented=closed.metrics(), continuous=continuous.metrics())
    for branch in ('storage', 'load'):
        total = result['continuous'][branch + '_uc']
        if total <= 0:
            raise Blocked('missing_current', branch=branch)
        result[branch + '_error_pct'] = abs(result['segmented'][branch + '_uc'] / total - 1) * 100
    result['checkpoints'] = [{'us': t, 'continuous_v': continuous.at(t, 'rail'), 'segmented_v': closed.at(t, 'rail')}
                             for t in sorted({t for t, _ in VBUS[1:]} | set(_SAMPLES) | {_STOP})]
    result['ok'] = (result['max_3v3_error_mv'] <= 2 and result['max_sample_offset_us'] <= 25
                    and result['storage_error_pct'] <= 1 and result['load_error_pct'] <= 1)
    return result


def run_e2(hub: Circuit, wet: Circuit, host: Host, *, decks=None) -> dict:
    closed, policy, segments = _feedback(hub, wet, host, None, decks)
    dark, control, control_segments = _feedback(hub, wet, host, 0, decks)
    detected = next((c for c in policy[1:] if c['peripherals_shed']), None)
    if detected is None:
        raise Blocked('unobserved_blackout', controls=policy)
    t = detected['time_us']
    before = _difference(closed, dark, through=t)
    on, off = closed.after(t), dark.after(t)
    # Compare storage at the same elapsed time while both rails are still live.
    sample = t + min(on['hold_us'], off['hold_us']) * .9
    for wave, metrics in ((closed, on), (dark, off)):
        metrics.update(sample_us=sample, vsys_v=wave.at(sample, 'vsys'), rail_v=wave.at(sample, 'rail'),
                       discharge_v_per_ms=(wave.at(t, 'vsys') - wave.at(sample, 'vsys')) * 1000 / (sample - t))
    relay = _replay(hub, wet, closed, policy, decks)
    after = _difference(closed, dark)
    prior = [c for c in policy[1:] if c['time_us'] < t]
    checks = dict(causal=max(before['max_3v3_error_mv'], before['max_vsys_error_mv']) <= .001,
                  timed=bool(prior) and t == min(s for s in _SAMPLES if s >= VBUS[-1][0]),
                  sensed=detected['vbus_mv'] < host.thresholds['VBUS'] and
                         all(c['vbus_mv'] >= host.thresholds['VBUS'] for c in prior),
                  pwm=detected['duty_permille'] == 120 and any(c['peripherals_shed'] and c['duty_permille'] == 0
                                                              for c in control[1:]),
                  gated=any(c['radar_gate'] for c in prior) and not detected['radar_gate'] and
                        closed.charge('radar_a') > on['radar_uc'] and all(c['battery_pulse'] for c in policy[1:]),
                  charge=on['load_uc'] > off['load_uc'] > 0, hold=0 < on['hold_us'] < off['hold_us'],
                  discharge=on['discharge_v_per_ms'] > off['discharge_v_per_ms'] > 0,
                  trajectories=on['vsys_v'] < off['vsys_v'] and after['max_3v3_error_mv'] > .001)
    return dict(ok=all(checks.values()) and relay['ok'], checks=checks, stimulus=_SUPPLIES, detected_us=t,
                peak_vsys_to_vbat_a=max(closed.reverse_a),
                observation='Hold last output through brownout. No claim of MCU operation below 3 V.',
                before=before, max_delta_mv={'3v3': after['max_3v3_error_mv'], 'vsys': after['max_vsys_error_mv']},
                closed=on, dark=off, controls=policy, dark_controls=control, segments=segments,
                dark_segments=control_segments, relay=relay)
