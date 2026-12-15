"""Shared D1 power branches and the combined R6 Hub and Wet bench.

The bench isolates the charger and the reverse-fitted TVS. The PMOS retains
its native body diode and can backfeed the current-limited reserve supply.
External loads are equivalent resistances at their specified operating points.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from ..runners.ngspice_runner import run_ngspice_batch
from ..toolchain import toolchain_root
from .contracts import ActiveBuzzer
from .modules import module_by_name
from .ngspice_relay import _pwl
from .physics_extractor import Blocked, Circuit
from .sense_model import _deck, _solve as _rows


@dataclass
class PowerTrace:
    """Absolute microseconds, volts, amperes. Positive storage current is discharge.

    load_a measures the Hub 3V3 loads. reverse_a is positive from VSYS to VBAT.
    radar_a and wet_rail belong to the independently powered second board.
    """
    us: list[float]
    vsys: list[float]
    rail: list[float]
    sense: list[float]
    battery: list[float]
    wet_rail: list[float]
    storage_a: list[float]
    load_a: list[float]
    radar_a: list[float]
    reverse_a: list[float]
    final: dict[str, float]
    deck: str
    max_abs_v: float


def _light_period_us():
    return 1_000_000 // module_by_name('NightLight').resources.ledc_timer[0].frequency_hz


def _drives(controls, start, stop, *, selected=None):
    """Expand C actuator changes on the free-running LEDC timebase before clipping."""
    period = _light_period_us()
    commands = {name: {} for name in ('light', 'buzzer', 'radar', 'bat_en')}
    for i, control in enumerate(controls):
        t = control['time_us']
        if t >= stop:
            break
        end = min(stop, controls[i+1]['time_us']) if i+1 < len(controls) else stop
        commands['buzzer'][t] = int(control['buzzer'])
        commands['radar'][t] = int(control['radar_gate'])
        # A bench 10 us aperture for the C high/sample/low pulse. Both R6
        # boards only have a pulldown on BAT_ADC_EN. The divider stays live.
        commands['bat_en'][t] = int(control['battery_gate'] or control['battery_pulse'])
        if control['battery_pulse'] and t + 10 < end:
            commands['bat_en'][t + 10] = int(control['battery_gate'])
        width = period * control['duty_permille'] / 1000
        if not 0 <= width <= period:
            raise ValueError('invalid light duty')
        light = commands['light']
        light[t] = int(t % period < width)
        if 0 < width < period:
            for edge in range(t - t % period, end, period):
                if edge > t:
                    light[edge] = 1
                if t < edge + width < end:
                    light[edge + width] = 0
    for name, changes in commands.items():
        if selected is not None and name not in selected:
            continue
        # A zero-volt ammeter carries the dimensionless drive command. The
        # GPIO high level and all load currents come from the local rail.
        points = []
        for t, level in changes.items():
            if not points:
                points.append((t, level))
            elif level != points[-1][1]:
                if t > points[-1][0]:
                    points.append((t, points[-1][1]))
                points.append((round(t + .2, 6), level))
        yield f'I_{name} 0 cmd_{name} {_pwl(points, start, stop)}'
        yield f'V_{name} cmd_{name} 0 0'


def _pins(c, part):
    return c.r(part, '1') + c.r(part, '2')


def _usb(hub, lines, start, stop, vbus, *, pads=None):
    jack = hub.one('CONNECTOR', {'A4': 'VBUS', 'A9': 'VBUS', 'A1': 'GND', 'A12': 'GND'})
    feed = hub.between('FUSE', 'VBUS', 'VBUS_PROT')
    ri = float(feed['source']['attributes']['Resistance - Initial (Ri) (Min)'].removesuffix('mΩ')) / 1000
    # The two USB contacts on each side of the supply are parallel.
    series = ri + _pins(hub, feed)
    for a, b in (('A4', 'A9'), ('A1', 'A12')):
        x, y = hub.r(jack, a), hub.r(jack, b)
        if x and y:
            series += x*y / (x+y)
    diode = hub.one('SS14', {'1': 'VSYS', '2': 'VBUS_PROT'})
    vf = float(diode['source']['attributes']['Forward Voltage (Vf@If)'].removesuffix('V@1A'))
    switch = hub.one('PMOS', {'1': 'OR_GATE'})
    hub.r(switch, '1')  # insulated gate
    if {switch['pin_nets']['2'], switch['pin_nets']['3']} != {'VBAT', 'VSYS'}:
        raise Blocked('invalid_oring', pins=switch['pin_nets'])
    source, drain = ('sys_pad', 'h_vbat') if hub.node(switch, '2') == 'VSYS' else ('h_vbat', 'sys_pad')
    # Only the legacy R6 generic DEVICE lacks the 10 V Rds rating.
    ron = .08 if pads is None else _logic_ron(switch)
    threshold = 1.2 if pads is None else _threshold(switch)
    sense = '9' if pads is None else pads['VBUS_SENSE_ADC']
    adc = hub.one('MCU', {'2': '3V3', ('8' if pads is None else pads['BAT_ADC']): 'BAT_ADC'})
    lines.extend([
        '* USB-C, cold PPTC minimum, SS14 250 mV knee with fitted 1 A point',
        f'Vusb vbus 0 {_pwl(vbus, start, stop)}', f'Rfuse vbus vbus_prot {series:.15g}',
        f'Bss14 vbus_prot vsys I={{max(0,v(vbus_prot,vsys)-.25)/{vf-.25+_pins(hub, diode):.15g}}}',
        f'Rgate vbus_prot or_gate {hub.resistance("VBUS_PROT", "OR_GATE"):.15g}',
        f'Rgate_down or_gate 0 {hub.resistance("OR_GATE", "GND"):.15g}',
        '* AO3401A: pin 3 drain to pin 2 source body diode, bidirectional channel.',
        f'* First-order {threshold} V threshold, 0.3 V transition scale, body 0.55 V + 0.2 ohm.',
        'Vreverse vsys probe_d 0',
        f'Rds_cu probe_d sys_pad {hub.r(switch, "3") + hub.r(switch, "2"):.15g}',
        f'Bbody {drain} {source} I={{max(0,v({drain},{source})-.55)/.2}}',
        'Bpmos sys_pad h_vbat I={v(sys_pad,h_vbat)*.5*(1+tanh((max(v(sys_pad),v(h_vbat))-v(or_gate)-'
        f'{threshold})/.3))/'
        f'{ron:.15g}}}',
        f'Rusb_hi vbus_prot divider {hub.resistance("VBUS_PROT", "VBUS_SENSE_ADC"):.15g}',
        f'Rusb_lo divider 0 {hub.resistance("VBUS_SENSE_ADC", "GND"):.15g}',
        'Rin sense 0 100meg',
    ])
    if pads is not None:
        clamp = hub.between('TVS', 'GND', 'VBUS_PROT')
        nodes = {'GND': '0', 'VBUS_PROT': 'vbus_prot'}
        lines.extend(['.model clamp D(Is=1e-10 N=1.5 Rs=0.05)',
                      f'Dinput {nodes[hub.node(clamp, "2")]} {nodes[hub.node(clamp, "1")]} clamp'])
    if hub.node(adc, sense):
        hub.one('MCU', {sense: 'VBUS_SENSE_ADC'})
        lines.append(f'Rsense divider sense {hub.r(adc, sense):.15g}')
    else:
        lines.append('* Open MCU pad 9. Only the ADC input leakage remains.')


def _capacitors(c, lines, states, prefix, net, rail, return_node='0'):
    parts = c.match('C', {'1': net, '2': 'GND'}) + c.match('C', {'2': net, '1': 'GND'})
    if not parts:
        raise Blocked('missing_reservoir', board=c.path.name, net=net)
    for i, part in enumerate(sorted(parts, key=lambda p: p['id'])):
        node = f'{prefix}_{net.lower()}_c{i}'
        states.append(node)
        # Sum both copper legs into the positive terminal, preserving the
        # differential voltage as a single node state across a UIC restart.
        lines.extend([f'R{node} {rail} {node} {_pins(c, part):.15g}',
                      f'C{node} {node} {return_node} {part["value_si"]:.15g}'])


def _gpio(c, lines, prefix, command, gate, pin):
    mcu = c.one('MCU', {pin: gate})
    node = f'{prefix}_{gate.lower()}'
    driver = 25 + c.r(mcu, pin)  # assumed MCU output resistance and copper
    lines.extend([f'B{node} {prefix}_load {node} I={{(v({prefix}_load)*i(V_{command})-v({node}))/{driver:.15g}}}',
                  f'R{node} {node} 0 {c.resistance(gate, "GND"):.15g}'])
    return node


def _amps(value):
    return float(value[:-2]) / 1000 if value.endswith('mA') else float(value.removesuffix('A'))


def _threshold(fet):
    rating = fet['source']['attributes']['Gate Threshold Voltage (Vgs(th)@Id)']
    return float(rating.split('V@')[0])


def _logic_ron(fet):
    # First-order derating for logic drive vs the fitted 10 V test point.
    rated = fet['source']['attributes']['Drain Source On Resistance (RDS(on)@Vgs,Id)']
    return 2 * float(rated.split('mΩ')[0]) / 1000


def _board(c, lines, states, prefix, cell_v, start, stop, *, pads=None):
    hub = prefix == 'h'
    vin, supply = ('VSYS', 'vsys') if hub else ('VBAT', 'w_vbat')
    cell, rail, load = (f'{prefix}_{n}' for n in ('vbat', 'rail', 'load'))
    conn = c.one('CONNECTOR', {'1': 'VBAT', '2': 'GND'})
    ldo = c.one('LDO', {'1': vin, '2': 'GND', '3': vin, '5': '3V3'})
    c.r(ldo, '3')  # enable tied to VIN
    attrs = ldo['source']['attributes']
    target = float(attrs['Output Voltage'].removesuffix('V'))
    limit = _amps(attrs['Output Current'])
    drop, rated = attrs['Dropout Voltage'].removesuffix(')').split('mV@(')
    rpass = float(drop) / (1000 * _amps(rated)) + c.r(ldo, '1') + c.r(ldo, '5')
    rreg = .08 + c.r(ldo, '5') + c.r(ldo, '2')
    if pads is None:
        adc, enable, button = ('8', '10', 'LOCAL_ACK_BTN') if hub else ('6', '9', 'TEST_BTN')
    else:
        adc, enable, button = pads['BAT_ADC'], None, 'ACK_BTN' if 'ACK_BTN' in pads else None
    mcu = c.one('MCU', {'1': 'GND', '2': '3V3', '3': 'EN', adc: 'BAT_ADC'})
    c.r(mcu, '3')
    run_ma = dict(module_by_name('ESP32Controller').physical.parameters)['run_ma']
    rcell = (4.7 if hub and pads is None else .2) + _pins(c, conn)
    source = _pwl([(0, 0.), (200, cell_v)], start, stop)
    lines.extend([
        f'* {prefix} bench source 200 us turn-on. {ldo["lcsc_id"]} series pass current, load line and dropout.',
        f'V{prefix}_cell {prefix}_source 0 {source}', f'R{prefix}_cell {prefix}_source {cell} {rcell:.15g}',
        f'B{prefix}_pass {supply} {rail} I={{max(0,min({limit},min(v({supply},{rail})/{rpass:.15g},'
        f'({target}-v({rail}))/{rreg:.15g})))}}',
        f'V{prefix}_load {rail} {load} 0', f'R{prefix}_mcu {load} 0 {target*1000/run_ma+_pins(c, mcu):.15g}',
        f'R{prefix}_top {cell} {prefix}_div {c.resistance("VBAT", "BAT_ADC"):.15g}',
        f'R{prefix}_bottom {prefix}_div 0 {c.resistance("BAT_ADC", "GND"):.15g}',
        f'R{prefix}_input {prefix}_div {prefix}_adc {c.r(mcu, adc):.15g}',
        f'R{prefix}_leak {prefix}_adc 0 100meg',
    ])
    if enable:
        _gpio(c, lines, prefix, 'bat_en', 'BAT_ADC_EN', enable)
    for net in (('EN', button) if button else ('EN',)):
        node = f'{prefix}_{net.lower()}'
        lines.append(f'R{node} {load} {node} {c.resistance("3V3", net):.15g}')
        _capacitors(c, lines, states, prefix, net, node)
    for net, bus in ((vin, supply), ('3V3', rail)):
        _capacitors(c, lines, states, prefix, net, bus, 'store' if hub else '0')


def _switched(c, lines, prefix, command, pin, gate, drain, resistance, *, fitted=False):
    gpio = _gpio(c, lines, prefix, command, gate, pin)
    fet = c.one('NMOS', {'1': gate, '2': 'GND', '3': drain})
    c.r(fet, '1')
    ron = _logic_ron(fet) + c.r(fet, '2') + c.r(fet, '3')
    # The R6 radar switches its return only. The V3 dual switch is below.
    if command == 'radar':
        device = c.one('CONNECTOR', {'1': 'VBAT', '2': drain, '4': 'GND'})
        lines.append('Vradar w_vbat radar_feed 0')
        supply = 'radar_feed'
    else:
        device = c.one('BUZZER' if command == 'buzzer' else 'CONNECTOR', {'1': '3V3', '2': drain})
        clamp = c.one('FLYBACK', {'1': '3V3', '2': drain})
        supply = f'{prefix}_load'
        lines.append(f'Bfly_{command} {drain} {supply} I={{max(0,v({drain},{supply})-.6)/{1+_pins(c, clamp):.15g}}}')
    threshold = _threshold(fet) if fitted else 1.
    lines.extend([f'Rload_{command} {supply} {drain} {resistance+_pins(c, device):.15g}',
                  f'Bfet_{command} {drain} 0 I={{v({drain})*min(1,max(0,(v({gpio})-{threshold})/1.5))/{ron:.15g}}}'])


def _radar(c, lines, states, prefix, pads, load_ohm):
    """Fitted high-side PMOS, its NMOS gate driver and isolated NMOS return."""
    gate = 'MMWAVE_PWR_GATE'
    jack = c.one('CONNECTOR', {'1': '3V3_RADAR_SW', '2': 'RADAR_RETURN', '3': '', '4': '', '5': 'RADAR_OUT'})
    high = c.one('PMOS', {'1': 'RADAR_GATE_N', '2': '3V3', '3': '3V3_RADAR_SW'})
    c.r(high, '1')
    rg = c.resistance('3V3', 'RADAR_GATE_N')
    gpio = _gpio(c, lines, prefix, 'radar', gate, pads[gate])
    for drain in ('RADAR_GATE_N', 'RADAR_RETURN'):
        fet = c.one('NMOS', {'1': gate, '2': 'GND', '3': drain})
        c.r(fet, '1')
        ron = _logic_ron(fet) + c.r(fet, '2') + c.r(fet, '3')
        lines.append(f'Bn_{drain} {drain} 0 I={{v({drain})*(1e-8+'
                     f'min(1,max(0,(v({gpio})-{_threshold(fet)})/1.5))/{ron:.15g})}}')
    ron = _logic_ron(high) + c.r(high, '2') + c.r(high, '3')
    cap = c.between('C', '3V3_RADAR_SW', 'RADAR_RETURN')
    # The return floats in the off state. Relay the *difference*, not either
    # terminal voltage. Model the disconnected radio's OT2 input as high-Z.
    sense = c.resistance('RADAR_OUT', 'MMWAVE_OUT') + c.r(jack, '5')
    states.append('radar_cap')
    lines.extend([
        '* One reversible logic-level PMOS channel. Assume 100 Mohm off and input impedances.',
        f'Rpull {prefix}_load radar_gate_n {rg:.15g}',
        f'Vradar {prefix}_load radar_source 0',
        'Bhigh radar_source radar_sw I={v(radar_source,radar_sw)*(1e-8+'
        f'min(1,max(0,(v(radar_source,radar_gate_n)-{_threshold(high)})/1.5))/{ron:.15g})}}',
        'Bradar_body radar_sw radar_source I={max(0,v(radar_sw,radar_source)-.55)/.2}',
        f'Rcap radar_sw radar_cap {_pins(c, cap):.15g}',
        f'Cradar radar_cap radar_return {cap["value_si"]:.15g}',
        f'Rradar radar_sw radar_return {load_ohm + _pins(c, jack):.15g}',
        f'Rot2 radar_return mmwave_out {sense:.15g}', 'Rinput mmwave_out 0 100meg',
    ])


def fitted_power(c: Circuit, pads: dict, controls: list, start: int, stop: int, *, vbus: list,
                 battery_v: float, radar_ohm: float | None, initial: dict | None = None):
    """Solve only the fitted board, retaining capacitor states across actuator boundaries."""
    usb = 'VBUS_SENSE_ADC' in pads
    prefix = 'h' if usb else 'w'
    lamp = 'NIGHT_LIGHT_PWM' in pads
    drives = (['light'] if lamp else []) + (['radar'] if radar_ohm else [])
    lines = ['* M3 D1, 0.2 ohm cell fixture. TVS forward model only. Nonessential loads idle.',
             *_drives(controls, start, stop, selected=drives)]
    states = []
    volts = {'rail': f'{prefix}_rail', 'adc': f'{prefix}_adc', 'cell': f'{prefix}_vbat'}
    currents = {'load_a': f'V{prefix}_load'}
    if usb:
        _usb(c, lines, start, stop, vbus, pads=pads)
        lines.append('Vstorage 0 store 0')
        volts.update(vsys='vsys', sense='sense', vbus='vbus', protected='vbus_prot')
        currents.update(reverse_a='Vreverse', usb_a='Vusb')
    _board(c, lines, states, prefix, battery_v, start, stop, pads=pads)
    if lamp:
        load = module_by_name('NightLight').electrical.external_load
        _switched(c, lines, prefix, 'light', pads['NIGHT_LIGHT_PWM'], 'NIGHT_LIGHT_PWM',
                  'NIGHT_LIGHT_LOW', 3300 / load.steady_current_ma, fitted=True)
    if radar_ohm:
        _radar(c, lines, states, prefix, pads, radar_ohm)
        volts.update(high='radar_sw', low='radar_return', gate='radar_gate_n')
        currents.update(radar_a='Vradar')
    if initial is not None and initial.keys() != set(states):
        raise ValueError('missing capacitor state')
    ic = [f'v({n})={initial[n] if initial is not None else 0:.17g}' for n in states]
    if radar_ohm:
        ic.append('v(radar_return)=0')
    lines.extend(['.ic ' + ' '.join(ic), '.options method=gear'])
    deck = _deck(lines, f'.tran 4u {stop-start}u 0 4u uic', [*volts.values(), *states], currents=currents.values())
    keys = [*volts, *states, *currents]
    samples = {key: [] for key in ('us', *volts, *currents)}
    for time, *values in _rows(deck, None):
        t = start + time * 1e6
        previous = samples['us'][-1] if samples['us'] else start
        if not 0 < t - previous <= 4.001:
            raise ValueError('invalid power time grid')
        samples['us'].append(t)
        for name, value in zip(keys, values, strict=True):
            if name in samples:
                samples[name].append(value)
    if not samples['us'] or abs(samples['us'][-1] - stop) > 1e-6:
        raise ValueError('incomplete power transient')
    final = dict(zip(states, values[len(volts):len(volts) + len(states)], strict=True))
    if radar_ohm:
        final['radar_cap'] -= samples['low'][-1]
    return samples, final, deck


def _solve(lines, states, initial, start, stop, executable):
    if initial is not None and (initial.keys() != set(states) or not all(map(isfinite, initial.values()))):
        raise ValueError('invalid capacitor restart state')
    lines.append('Vstorage 0 store 0')
    # All elements in this reduced model have two terminals, including the
    # behavioral branches. Probe every node, including internal copper pads.
    probes = ['vsys', 'h_rail', 'sense', 'h_adc', 'w_rail']
    internal = sorted({node for line in lines if not line.startswith('*') for node in line.split()[1:3]}
                      - {'0', *probes, *states})
    columns = [*(f'v({n})' for n in probes), 'i(Vstorage)', 'i(Vh_load)', 'i(Vradar)', 'i(Vreverse)',
               *(f'v({n})' for n in states)]
    lines.extend(['.ic ' + ' '.join(f'v({n})={initial[n] if initial is not None else 0:.17g}' for n in states),
                  '.options reltol=1e-6 method=gear', f'.tran 4u {stop-start}u 0 4u uic',
                  '.control', 'set wr_singlescale', 'set numdgt=15', 'run', 'wrdata power.dat ' + ' '.join(columns),
                  'print ' + ' '.join(f'maximum(abs(v({n})))' for n in internal) + ' > peaks.dat',
                  'quit', '.endc', '.end', ''])
    deck = '\n'.join(lines)
    tmp = toolchain_root(ci=os.environ.get('CI') == 'true') / 'tmp'
    tmp.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='v3-power-', dir=tmp.resolve()) as work:
        result = run_ngspice_batch(deck, output_dir=work, executable=executable)
        data, peaks = Path(work) / 'power.dat', Path(work) / 'peaks.dat'
        if not result['ok'] or not data.is_file() or not peaks.is_file() or 'aborted' in result['stderr'].lower():
            raise RuntimeError(f"ngspice power: {result['stderr']} {result['stdout'][-500:]}")
        maxima = [float(line.split('=')[1]) for line in peaks.read_text('ascii').splitlines() if '=' in line]
        if len(maxima) != len(internal) or not all(map(isfinite, maxima)):
            raise ValueError('missing or invalid electrical peak')
        peak = max(maxima)
        times = []
        vectors = [[] for _ in range(9)]
        with data.open(encoding='ascii') as rows:
            for line in rows:
                values = tuple(map(float, line.split()))
                if len(values) != len(columns)+1 or not all(map(isfinite, values)):
                    raise ValueError('missing or invalid power transient data')
                t = start + values[0]*1e6
                if t <= (times[-1] if times else start):
                    raise ValueError('invalid transient time grid')
                times.append(t)
                for i, vector in enumerate(vectors, 1):
                    vector.append(values[i])
                peak = max(peak, *map(abs, values[1:6]), *map(abs, values[10:]))
    if not times or abs(times[-1] - stop) > 1e-6:
        raise ValueError('incomplete power transient')
    return PowerTrace(times, *vectors, dict(zip(states, values[10:], strict=True)), deck, peak)


def power_segment(hub: Circuit, wet: Circuit, start_us: int, stop_us: int, controls: list[dict], *,
                  vbus: list[tuple[int, float]], battery_v: float, wet_battery_v: float,
                  initial: dict | None = None, executable=None) -> PowerTrace:
    """Solve (start_us, stop_us] from zero charge or the preceding trace.final.

    Supply and command timestamps are absolute, including on a UIC restart.
    The bench broadcasts the C radar and battery test controls to the Wet board.
    """
    if not 0 <= start_us < stop_us or not controls or controls[0]['time_us'] > start_us:
        raise ValueError('missing initial control or invalid time interval')
    if (not vbus or vbus[0][0] != 0 or any(not isfinite(v) or v < 0 for _, v in vbus)
            or any(not isfinite(v) or v < 0 for v in (battery_v, wet_battery_v))):
        raise ValueError('invalid bench supply')
    lines = ['* D1 bench, charger and TVS isolated. 4.7 ohm Hub reserve, independent 0.2 ohm Wet supply.',
             '* External Wet 38 ohm radar dummy on VBAT, switched return only. No peripheral qualification.',
             '* Active DC buzzer, 5 kHz light PWM, 10 us BAT_ADC_EN test pulse. No thermal model.',
             *_drives(controls, start_us, stop_us)]
    states = []
    _usb(hub, lines, start_us, stop_us, vbus)
    _board(hub, lines, states, 'h', battery_v, start_us, stop_us)
    _board(wet, lines, states, 'w', wet_battery_v, start_us, stop_us)
    lamp = module_by_name('NightLight').electrical.external_load
    _switched(hub, lines, 'h', 'light', '31', 'NIGHT_LIGHT_PWM', 'NIGHT_LIGHT_LOW', 3300/lamp.steady_current_ma)
    _switched(hub, lines, 'h', 'buzzer', '33', 'BUZZER_PWM', 'BUZZER_LOW', 3300/ActiveBuzzer().steady_current_ma)
    _switched(wet, lines, 'w', 'radar', '12', 'MMWAVE_PWR_GATE', 'RADAR_RETURN', 38.)
    return _solve(lines, states, initial, start_us, stop_us, executable)
