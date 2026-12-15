"""M3 physical qualification of a saved native board, independent of its project name."""
from __future__ import annotations

from hashlib import sha256
from itertools import pairwise
from math import dist
from pathlib import Path
import re
import subprocess

from tools.eda_boundary.v3_elib import XH_250
from ..z3_architect import ADC1_VALID_GPIOS, ESP32_WROOM_GPIO_SYMBOL_PINS, INPUT_ONLY_GPIOS
from .cosim import fitted_feedback
from .cosim_bridge import Host
from .extraction_controls import input_polarity
from .physics_extractor import Blocked, extract
from .power_model import _amps
from .sense_model import _ct, _loops, _mcu_pad, _stimulus, _transient

_XH = {**XH_250, 'C146128': 5}
_GPIO = {pin: gpio for gpio, pin in ESP32_WROOM_GPIO_SYMBOL_PINS.items()}
_WATTS = 2200
_TICK = 10_000


def _connectors(c):
    positions = {(r['ref'], r['pin']): (r['x_mm'], r['y_mm']) for r in c.copper}
    result = []
    for part in c.parts.values():
        ref, sku = part['ref'], part['lcsc_id']
        if sku not in _XH:
            if part['catalog_id'].startswith('conn_xh_'):
                raise Blocked('unqualified_xh', ref=ref, lcsc_id=sku)
            continue
        n = _XH[sku]
        centers = [positions[ref, str(i)] for i in range(1, n + 1)]
        pitch = [dist(a, b) for a, b in pairwise(centers)]
        expected = 2.54 if n == 5 else 2.5
        radar = part['pin_nets']['1'] == '3V3_RADAR_SW'
        result.append(dict(ref=ref, lcsc_id=sku, pitch_mm=pitch, expected_mm=expected,
                           ok=(radar == (n == 5) and all(abs(p - expected) <= .01 for p in pitch))))
    return result


def _ports(c):
    nets = {r['net'] for r in c.copper}
    required = {'BAT_ADC'}
    for indicators, roles in [({'VBUS', 'VBUS_PROT', 'OR_GATE', 'VSYS'}, {'VBUS_SENSE_ADC'}),
                              ({'NIGHT_LIGHT_PWM', 'NIGHT_LIGHT_LOW'}, {'NIGHT_LIGHT_PWM'}),
                              ({'ACK_BTN'}, {'ACK_BTN'}), ({'WATER_ADC'}, {'WATER_ADC'}),
                              ({'RADAR_RETURN', '3V3_RADAR_SW', 'MMWAVE_OUT', 'MMWAVE_PWR_GATE'},
                               {'MMWAVE_OUT', 'MMWAVE_PWR_GATE'}),
                              ({'CT_SENSE', 'VREF_DIV', 'CT_LO_ADC', 'CT_HI_ADC'}, {'CT_LO_ADC', 'CT_HI_ADC'})]:
        if nets & indicators:
            required.update(roles)
    required.update(net for net in nets if re.fullmatch(r'EOLR_ADC(?:_\d+)?', net))
    pads = {net: _mcu_pad(c, net) for net in sorted(required)}
    gpios = {}
    for net, pad in pads.items():
        gpio = _GPIO.get(pad)
        if (gpio is None or ('_ADC' in net and gpio not in ADC1_VALID_GPIOS)
                or (net in ('NIGHT_LIGHT_PWM', 'MMWAVE_PWR_GATE') and gpio in INPUT_ONLY_GPIOS)):
            raise Blocked('unusable_gpio', net=net, pad=pad)
        gpios[net] = gpio
    return pads, gpios


def _protection(c, decks):
    fuse = c.between('FUSE', 'VBUS', 'VBUS_PROT')
    attrs = fuse['source']['attributes']
    hold, trip = _amps(attrs['Hold Current']), _amps(attrs['Trip Current'])
    ptc = dict(ok=fuse['lcsc_id'] == 'C80270' and hold == 1 and trip > hold, lcsc_id=fuse['lcsc_id'],
               ref=fuse['ref'], part=attrs['Manufacturer Part'], hold_a=hold, trip_a=trip,
               ri_min_ohm=float(attrs['Resistance - Initial (Ri) (Min)'].removesuffix('mΩ')) / 1000)
    tvs = input_polarity(c, decks)
    tvs['ok'] = (tvs['lcsc_id'] == 'C113952' and tvs['status'] == 'PASS' and tvs['fitted_v'] >= 4.95
                 and tvs['pad_1_cathode'] == 'VBUS_PROT' and tvs['pad_2_anode'] == 'GND')
    return dict(input_protection=tvs, ptc=ptc)


def _loop(c, host, net, gpio, supply, decks):
    edges = [(3 * _TICK * i, state) for i, state in enumerate(('ARMED', 'PANIC', 'OPEN', 'SHORT'))]
    lines = ['* M3 single loop. External 10k EOL, 3.3k changeover contact.', f'Vrail 3V3 0 {supply:.15g}']
    _loops(c, lines, net, (1., 1.), _stimulus(edges, False, 0))
    trace = _transient(lines, {'loop': net}, len(edges) * 3 * _TICK)
    decks[f'D3-{net}.cir'] = trace.deck
    host.reset(pins={'EOLR_ADC': gpio})
    samples = []
    pending = 0
    previous = 'ARMED'
    for time, state in edges:
        for frame in range(1, 4):
            now = time + frame * _TICK - _TICK // 2
            mv = round(1000 * trace.at(now)['loop'])
            result = host.tick(now, eolr_mv=mv)
            if frame == 3:
                pending |= host.loop_events[state]
                previous = state
            ok = (result['stable_frames'] == frame and result['state'] == 'CARE_V3_' + previous
                  and result['active_events'] == host.loop_events[previous] and result['pending_events'] == pending
                  and result['alarm'] == bool(pending) and (frame < 3 or result['confirmed'])
                  and (frame < 3 or result['frame_events'] == pending))
            samples.append(dict(ok=ok, stimulus=state, time_us=now, adc_mv=mv, state=result['state'],
                                stable_frames=result['stable_frames'], events=result['active_events']))
    return dict(ok=all(s['ok'] for s in samples), net=net, gpio=gpio, samples=samples,
                top_ohm=c.resistance('3V3', net), bottom_ohm=c.resistance(net, 'GND'))


def _sensors(c, host, gpios, supply, decks):
    ct, water = 'CT_LO_ADC' in gpios, 'WATER_ADC' in gpios
    offset = 20_000 if ct else 0
    step = host.proof['ct_step_us'] if ct else _TICK
    window = step * host.proof['ct_samples']
    stop = 4 * window if ct else 4 * _TICK
    lines = ['* M3 isolated sensor fixture on measured regulated rail', f'Vrail 3V3 0 {supply:.15g}']
    probes = {}
    if ct:
        _ct(c, lines, _WATTS)
        probes.update(lo='CT_LO_ADC', hi='CT_HI_ADC', vref='VREF_DIV')
    if water:
        jack = c.one('CONNECTOR', {'1': '3V3', '2': 'WATER_ADC'})
        # Open circuit -> 10 kohm external wet probe -> open. Wet transition
        # intentionally falls inside the HI cycle, clear before its publication.
        wet_ohm = 10_000 + c.r(jack, '1') + c.r(jack, '2')
        start = offset + 25_000
        lines.extend([f'Rdown water_adc 0 {c.resistance("WATER_ADC", "GND"):.15g}',
                      f'Iwet 0 wet PWL(0 0 {start-1}u 0 {start}u 1 {start+9999}u 1 {start+10000}u 0)',
                      'Vwet wet 0 0', f'Bwet 3V3 water_adc I={{v(3V3,water_adc)*i(Vwet)/{wet_ohm:.15g}}}'])
        probes['water'] = 'WATER_ADC'
    trace = _transient(lines, probes, stop, offset)
    decks['D2-sensors.cir'] = trace.deck
    pins = {k: v for k, v in gpios.items() if k in ('WATER_ADC', 'CT_LO_ADC', 'CT_HI_ADC')}
    host.reset(ct='async' if ct else 'off', calibrated=ct, pins=pins)
    event = host.proof['water_event']
    ticks, windows = [], []
    for t in range(0, stop + 1, step):
        point = trace.at(t)
        if ct and t:
            host.sample(t, round(1000 * point['lo']), round(1000 * point['hi']))
        if t % _TICK:
            continue
        mv = round(1000 * point.get('water', 0))
        out = host.tick(t, water_mv=mv)
        ticks.append(dict(time_us=t, blocked_us=out['blocked_us'], adc_mv=mv,
                          wet=bool(out['active_events'] & event), latched=bool(out['pending_events'] & event),
                          sent=bool(out['frame_events'] & event), ct_pending_high=out['ct_pending_high'],
                          sample_count=out['sample_count']))
        if ct and t and t % (2 * window) == 0:
            windows.append(dict(time_us=t, valid=out['ct_valid'], high=out['ct_high'], watts=out['watts'],
                                error_pct=100 * abs(out['watts'] / _WATTS - 1), risk_windows=out['risk_windows']))
    result = {}
    if water:
        result['water'] = dict(ok=all(row['wet'] == (row['time_us'] == 30_000)
                                      and row['latched'] == (row['time_us'] >= 30_000) for row in ticks)
                               and ticks[3]['sent'], pulldown_ohm=c.resistance('WATER_ADC', 'GND'),
                               probe_ohm=10_000, ticks=ticks)
    if ct:
        ok = (all(t['blocked_us'] == 0 for t in ticks) and len(windows) == 2
              and ticks[3]['ct_pending_high'] and 0 < ticks[3]['sample_count'] < host.proof['ct_samples']
              and all(w['valid'] and w['high'] and w['error_pct'] <= 5 for w in windows)
              and windows[-1]['risk_windows'] == 2)
        result['ct'] = dict(ok=ok, stimulus_w=_WATTS, sample_step_us=step, window_us=window, mode='async',
                            watts=windows[-1]['watts'], error_pct=windows[-1]['error_pct'], windows=windows,
                            max_blocked_us=max(row['blocked_us'] for row in ticks))
    return result


def greenfield_physics(path: Path, *, decks=None) -> dict:
    """Return JSON-safe evidence. Keep caller-provided decks distinct across PCBs."""
    records = {}
    report = {}
    try:
        c = extract(path)
        report.update(source_sha256=sha256(c.path.read_bytes()).hexdigest(), electrical_sha256=c.electrical_digest(),
                      pcb_uuid=c.board.pcb_uuid, components=len(c.parts), connectors=_connectors(c))
        pads, gpios = _ports(c)
        report.update(pads=pads, gpios=gpios)
        if 'VBUS_SENSE_ADC' in pads:
            report.update(_protection(c, records))
        with Host() as host:
            report['host'] = host.proof
            report.update(fitted_feedback(c, host, pads, gpios, records))
            rail = report['battery']['readings'][0]['rail_v']
            loops = [_loop(c, host, net, gpio, rail, records) for net, gpio in gpios.items() if net.startswith('EOLR_')]
            if loops:
                report['eolr'] = dict(ok=all(loop['ok'] for loop in loops), channels=loops)
            if 'CT_LO_ADC' in pads or 'WATER_ADC' in pads:
                report.update(_sensors(c, host, gpios, rail, records))
        checks = [value['ok'] for value in report.values() if isinstance(value, dict) and 'ok' in value]
        ok = bool(report['connectors']) and all(r['ok'] for r in report['connectors']) and all(checks)
        report.update(ok=ok, status='PASS' if ok else 'FAIL',
                      scope='042 functional checks. First-order switches and load steps. No battery, inrush, '
                            'thermal, brownout recovery or hardware safety qualification.')
    except Blocked as exc:
        report.update(ok=False, status='BLOCKED', reason=exc.reason, detail=exc.detail)
    except (KeyError, OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        report.update(ok=False, status='BLOCKED', reason=str(exc))
    if records:
        hashes = report['deck_sha256'] = {}
        for name, text in records.items():
            key = f'{report["pcb_uuid"]}-{name}'
            hashes[key] = sha256(text.encode()).hexdigest()
            if decks is not None:
                decks[key] = text
    return report
