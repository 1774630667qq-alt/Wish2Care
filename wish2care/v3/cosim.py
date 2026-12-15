"""Virtual µs clock for a compiled controller and the extracted D1 power network."""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass, field
from itertools import pairwise
from math import fsum

from .cosim_bridge import Host
from .physics_extractor import Circuit, Blocked
from .contracts import RADAR_PROFILE_RD_03L_V2
from .power_model import _light_period_us, fitted_power, power_segment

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


def _excursion(wave, key, threshold, *, below=False):
    """Integrate the piecewise-linear grid, including partial threshold crossings."""
    direction = -1 if below else 1
    duration = area = 0.
    for (t0, t1), (a, b) in zip(pairwise(wave['us']), pairwise(wave[key])):
        x, y = direction * (a - threshold), direction * (b - threshold)
        if max(x, y) <= 0:
            continue
        dt = t1 - t0
        if min(x, y) < 0:
            dt *= max(x, y) / abs(x - y)
        duration += dt
        area += dt * (max(0., x) + max(0., y)) / 2
    return duration, area


def fitted_feedback(c: Circuit, host: Host, pads: dict, gpios: dict, decks: dict) -> dict:
    """M3 single-board power bench. Observe the GPIO effect against an identical restart."""
    usb = 'VBUS_SENSE_ADC' in pads
    lamp = 'NIGHT_LIGHT_PWM' in pads
    radar = 'MMWAVE_PWR_GATE' in pads
    profile = RADAR_PROFILE_RD_03L_V2
    # Use the specified source-capacity test load to check the switch, not
    # the much smaller average current as an estimate of peak demand.
    radar_ohm = profile.nominal_voltage_v * 1000 / profile.peak_current_ma if radar else None
    pins = {k: gpios[k] for k in ('VBUS_SENSE_ADC', 'BAT_ADC', 'NIGHT_LIGHT_PWM',
                                   'MMWAVE_OUT', 'MMWAVE_PWR_GATE') if k in pads}
    host.reset(pins=pins)
    controls = [_OFF]
    segments, ticks = [], []

    def segment(name, start, stop, commands, initial):
        values, final, deck = fitted_power(c, pads, commands, start, stop, initial=initial,
                                         vbus=VBUS if usb else [], battery_v=3.8, radar_ohm=radar_ohm)
        decks[f'D1-{name}.cir'] = deck
        segments.append(dict(name=name, start_us=start, stop_us=stop, samples=len(values['us']),
                             initial=initial, final=final, min_rail_v=min(values['rail']), rail_v=values['rail'][-1]))
        return values, final

    def tick(t, *interval):
        wave = interval[-1]
        if wave['rail'][-1] < 3:
            raise Blocked('unpowered_adc_tick', time_us=t, rail_v=wave['rail'][-1],
                          min_rail_v=min(min(w['rail']) for w in interval))
        # A source edge can split the interval between two CPU observations.
        # Never carry CPU state across a brownout in either segment.
        restart = bool(ticks) and any(min(w['rail']) < 3 for w in interval)
        if restart:
            host.reset(pins=pins)
        battery = round(1000 * wave['adc'][-1])
        sense = round(1000 * wave['sense'][-1]) if usb else 0
        out = host.tick(t, vbus_mv=sense, battery_mv=battery)
        controls.append(dict(out, time_us=t))
        ticks.append(dict(time_us=t, independent_restart=restart, adc_mv=battery,
                          battery_mv=out['battery_mv'], cell_v=wave['cell'][-1],
                          rail_v=wave['rail'][-1], vbus_mv=sense, shed=out['peripherals_shed'],
                          pwm=out['duty_permille'], radar=out['radar_gate'], battery_pulse=out['battery_pulse']))

    before, state = segment('initial', 0, 2000, controls, None)
    tick(2000, before)
    result = {'safety_risks': []}
    if usb:
        unplug = VBUS[-2][0]
        steady, state = segment('steady', 2000, unplug, controls, state)
        transfer, state = segment('transfer', unplug, 3000, controls, state)
        tick(3000, steady, transfer)
        q = c.one('PMOS', {'1': 'OR_GATE'})
        # The handoff specification applies only with external 5 V present.
        # Separately expose the transient when the gate goes low on unplug.
        first = bisect_left(before['us'], VBUS[1][0] - 1e-6)
        if (abs(before['us'][first] - VBUS[1][0]) > 1e-6
                or any(abs(v - 5.) > 1e-6 for v in before['vbus'][first:])
                or any(abs(v - 5.) > 1e-6 for v in steady['vbus'])):
            raise Blocked('missing_5v_plateau')
        reverse_ma = 1000 * max(0., max(before['reverse_a'][first:]), max(steady['reverse_a']))
        peak = max(range(len(transfer['us'])), key=transfer['reverse_a'].__getitem__)
        source, drain = q['pin_nets']['2'], q['pin_nets']['3']
        duration, _ = _excursion(transfer, 'reverse_a', .001)
        _, charge_back = _excursion(transfer, 'reverse_a', 0.)
        if duration:
            result['safety_risks'].append('On unplug, reservoir discharge through the enabled PMOS drives current '
                                          'into the cell. Verify reverse blocking and cell limits before hardware use.')
        result['oring'] = dict(ok=q['lcsc_id'] == 'C15127' and source == 'VSYS' and drain == 'VBAT'
                               and reverse_ma <= 1 and before['vsys'][-1] > before['cell'][-1] and
                               before['protected'][-1] > 4.75 and -before['usb_a'][-1] > .01,
                               ref=q['ref'], lcsc_id=q['lcsc_id'], source=source, drain=drain,
                               peak_vsys_to_vbat_ma=reverse_ma, samples_at_5v=len(before['us'])-first+len(steady['us']),
                               powered_window_us=[VBUS[1][0], unplug], unplug_window_us=[unplug, 3000],
                               unplug_peak_ma=1000 * max(0., transfer['reverse_a'][peak]),
                               unplug_peak_us=transfer['us'][peak],
                               unplug_above_1ma_us=duration, unplug_reverse_uc=charge_back,
                               unplug_min_rail_v=min(transfer['rail']),
                               unplug_below_3v_us=_excursion(transfer, 'rail', 3., below=True)[0],
                               vsys_v=before['vsys'][-1], protected_v=before['protected'][-1],
                               usb_ma=-before['usb_a'][-1] * 1000)
        # Give the switched radar reservoir the same 3 ms discharge window
        # as the battery-only fixture. Keep the C outputs throughout backup.
        stop = 6000 if radar else 5000
        after, _ = segment('backup', 3000, stop, controls, state)
        backup_min = min(after['rail'])
        backup_below = _excursion(after, 'rail', 3., below=True)[0]
        if result['oring']['unplug_min_rail_v'] < 3 or backup_min < 3:
            result['safety_risks'].append('MCU supply falls below 3 V during unplug or backup. '
                                          'Continuous control through power loss is not demonstrated.')
        checks = dict(usb=ticks[0]['vbus_mv'] >= host.thresholds['VBUS'] and not ticks[0]['shed'],
                      loss=ticks[1]['vbus_mv'] < host.thresholds['VBUS'] and ticks[1]['shed'],
                      alive=not ticks[1]['independent_restart'] and backup_min >= 3,
                      discharging=after['reverse_a'][-1] < -.01)
        result['ups'] = dict(detected_us=ticks[1]['time_us'], ticks=ticks, checks=checks,
                             backup_vsys_v=after['vsys'][-1], backup_rail_v=after['rail'][-1],
                             backup_min_rail_v=backup_min, backup_below_3v_us=backup_below)
        if lamp:
            dark, _ = segment('dark', 3000, stop, [*controls[:-1], dict(controls[-1], duty_permille=0)], state)
            on, dark_charge = (_excursion(wave, 'load_a', 0.)[1] for wave in (after, dark))
            # Both traces start with the same radar load. Compare a full settled
            # PWM cycle, keeping the entire backup waveform for brownout checks.
            start = stop - _light_period_us()
            lit_min, dark_min = (min(v for t, v in zip(w['us'], w['rail']) if t >= start) for w in (after, dark))
            checks.update(pwm=ticks[0]['pwm'] == 0 and ticks[1]['pwm'] == 120, load=on > dark_charge > 0,
                          feedback=lit_min < dark_min)
            result['ups'].update(load_uc=on, dark_load_uc=dark_charge, min_rail_v=lit_min,
                                 dark_min_rail_v=dark_min, feedback_window_us=[start, stop])
        result['ups']['ok'] = all(checks.values())
    if radar:
        if usb:
            active, off = steady, after
            policy = (checks['usb'] and checks['loss'] and ticks[0]['radar'] and not ticks[1]['radar'])
            control = 'C enables radar on USB and sheds it on VBUS loss.'
        else:
            active, state = segment('radar', 2000, 4000, controls, state)
            tick(4000, active)
            # With no USB ADC the C policy leaves the radar on. Only this
            # fixture needs a deliberate GPIO intervention to test isolation.
            disabled = [*controls[:-1], dict(controls[-1], radar_gate=False)]
            off, _ = segment('gate-low', 4000, 7000, disabled, state)
            policy = all(t['radar'] and not t['shed'] for t in ticks)
            control = 'C enables radar on battery. Forced GPIO low tests hardware isolation.'
        jack = c.one('CONNECTOR', {'1': '3V3_RADAR_SW', '2': 'RADAR_RETURN'})
        on_v = active['high'][-1] - active['low'][-1]
        on_v *= radar_ohm / (radar_ohm + c.r(jack, '1') + c.r(jack, '2'))
        off_v = abs(off['high'][-1] - off['low'][-1])
        on_a, off_a = active['radar_a'][-1], abs(off['radar_a'][-1])
        below, _ = _excursion(active, 'rail', 3., below=True)
        if below:
            result['safety_risks'].append('Radar inrush pulls the MCU supply below 3 V. Gate held by bench. '
                                          'Verify a slew-limited switch and power integrity before hardware use.')
        result['radar'] = dict(ok=policy
                                and abs(before['radar_a'][-1]) < 1e-6 and off_a < 1e-6 and off_v < .01
                                and profile.min_voltage_v <= on_v <= profile.max_voltage_v
                                and on_a > .9 * profile.peak_current_ma / 1000,
                                supply='3V3_RADAR_SW', return_net='RADAR_RETURN', test_load_ohm=radar_ohm,
                                on_v=on_v, off_v=off_v, on_ma=on_a*1000, off_ua=off_a*1e6,
                                enable_min_rail_v=min(active['rail']), enable_below_3v_us=below,
                                enable_us=ticks[0]['time_us'], enable_peak_ma=1000 * max(active['radar_a']),
                                enable_peak_us=active['us'][active['radar_a'].index(max(active['radar_a']))],
                                rail_min_us=active['us'][active['rail'].index(min(active['rail']))], ticks=ticks,
                                control=control)
    result['battery'] = dict(ok=all(t['rail_v'] >= 3 and 3 <= t['cell_v'] <= 4.2 and not t['battery_pulse']
                                    and abs(t['battery_mv'] - 1000 * t['cell_v']) <= 10 for t in ticks),
                             cell_source_v=3.8, top_ohm=c.resistance('VBAT', 'BAT_ADC'),
                             bottom_ohm=c.resistance('BAT_ADC', 'GND'), readings=ticks)
    result['power_segments'] = segments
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
