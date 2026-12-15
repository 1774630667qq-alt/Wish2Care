"""Bind the native M2 experiments to the modules actually selected for one board."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from tools.eda_boundary.v3_elib import XH_250
from wish2care.v3.greenfield_physics import greenfield_physics
from wish2care.v3.native import parse_native_epcb2
from wish2care.z3_architect import ESP32_WROOM_GPIO_SYMBOL_PINS, UART0_CONSOLE_GPIOS

from .netlist import _fitted


# The physical bench observes a subset of the MCU roles. ACK and the lamp
# have measured pads but no standalone experiment of their own.
_BENCHES = {
    'PowerInputUSB': ('input_protection', 'ptc'), 'PowerORing': ('oring', 'ups'),
    'BatterySupply': ('battery',), 'RadarPresence': ('radar',), 'SupervisedLoop': ('eolr',),
    'WaterSense': ('water',), 'DualRangeCT': ('ct',), 'NightLight': (), 'HumanAck': (),
}
_XH = {**XH_250, 'C146128': 5}


def _need(condition, reason):
    if not condition:
        raise ValueError(reason)


def _bindings(native, parts, board):
    expected, probes, modules = Counter(), {}, set()
    for module, _, candidates in _fitted(board):
        name = module['module']
        modules.add(name)
        if name in _BENCHES:
            probes.update(module['gpio'])
        for item in candidates:
            expected[module['instance_id'], name, item.catalog_id, item.lcsc_id] += item.quantity
    actual = Counter((p['instance_id'], p['module'], p['catalog_id'], p['sku']) for p in parts.values())
    _need(expected == actual, 'physics parts disagree with fitted module selection')
    _need(parts and native.components.keys() == parts.keys(), 'physics component set')
    for ref, saved in native.components.items():
        p = parts[ref]
        _need(p['ref'] == ref and saved['lcsc_id'] == p['sku'] and saved['pin_nets'] == p['pins'],
              f'{ref}: native physics component or pad mismatch')

    controller, = (p['pin_nets'] for p in native.components.values() if p['lcsc_id'] == 'C328062')
    # Check every assigned pin, including digital outputs outside the analogue bench.
    pins = {gpio: controller[pad] for gpio, pad in ESP32_WROOM_GPIO_SYMBOL_PINS.items()
            if gpio not in UART0_CONSOLE_GPIOS and controller[pad]}
    _need(len(pins) == len(board['gpio']) and all(board['gpio'].get(role) == gpio for gpio, role in pins.items()),
          'native controller GPIO mismatch')
    return modules, probes


def _connectors(report, parts):
    expected = {ref: p['sku'] for ref, p in parts.items() if p['sku'] in _XH}
    for row in report['connectors']:
        ref = row['ref']
        sku = expected.pop(ref)
        pitch = 2.54 if sku == 'C146128' else 2.5
        _need(row['ok'] is True and row['lcsc_id'] == sku and len(row['pitch_mm']) == _XH[sku] - 1
              and all(abs(p - pitch) <= .01 for p in row['pitch_mm']), f'{ref}: XH pitch')
    _need(not expected and report['connectors'], 'incomplete XH measurements')


def _measurements(report, modules, probes):
    required = {key for name in modules for key in _BENCHES.get(name, ())}
    for keys in _BENCHES.values():
        for key in keys:
            _need((key in report) == (key in required) and (key not in report or report[key]['ok'] is True),
                  f'{key}: missing, unexpected or failed physics experiment')
    _need(report['gpios'] == probes and report['pads'] ==
          {net: ESP32_WROOM_GPIO_SYMBOL_PINS[gpio] for net, gpio in probes.items()}, 'physics GPIO coverage')
    if 'input_protection' in required:
        tvs, ptc = report['input_protection'], report['ptc']
        _need(ptc['lcsc_id'] == 'C80270' and ptc['hold_a'] == 1 and ptc['ri_min_ohm'] == .06,
              'USB PTC rating')
        _need(tvs['lcsc_id'] == 'C113952' and tvs['status'] == 'PASS' and tvs['source_series_ohm'] == 50
              and tvs['pad_1_cathode'] == 'VBUS_PROT' and tvs['pad_2_anode'] == 'GND' and tvs['fitted_v'] >= 4.95,
              'USB TVS polarity or voltage')
    if 'oring' in required:
        q = report['oring']
        _need(q['lcsc_id'] == 'C15127' and q['source'] == 'VSYS' and q['drain'] == 'VBAT'
              and q['samples_at_5v'] > 1 and 0 <= q['peak_vsys_to_vbat_ma'] <= 1, '5 V OR-ing reverse current')
        # The 1 mA limit applies during the powered plateau. A transfer spike
        # must remain visible as a separate hardware safety counterexample.
        if q['unplug_peak_ma'] > 1:
            _need(q['unplug_above_1ma_us'] > 0 and q['unplug_reverse_uc'] > 0 and report['safety_risks'],
                  'missing unplug reverse-current warning')
        if 'NightLight' in modules:
            ups = report['ups']
            _need(ups['load_uc'] > ups['dark_load_uc'] > 0 and ups['min_rail_v'] < ups['dark_min_rail_v'],
                  'missing blackout load feedback')
    if 'radar' in required:
        radar = report['radar']
        _need(3 <= radar['on_v'] <= 3.6 and radar['on_ma'] > 180 and radar['off_v'] < .01
              and radar['off_ua'] < 1, 'radar supply isolation')
        if radar['enable_min_rail_v'] < 3:
            _need(report['safety_risks'] and radar['enable_below_3v_us'] > 0 and radar['ticks'][-1]['independent_restart'],
                  'missing radar brownout warning or independent restart')
    if 'eolr' in required:
        loops = {net: gpio for net, gpio in probes.items() if net.startswith('EOLR_ADC')}
        for channel in report['eolr']['channels']:
            _need(channel['ok'] is True and loops.pop(channel['net']) == channel['gpio']
                  and [s['state'] for s in channel['samples'][2::3]] ==
                  ['CARE_V3_ARMED', 'CARE_V3_PANIC', 'CARE_V3_OPEN', 'CARE_V3_SHORT'], 'EOLR four-state trace')
        _need(not loops, 'missing EOLR channel')
    if 'ct' in required:
        ct = report['ct']
        _need(ct['stimulus_w'] == 2200 and ct['mode'] == 'async' and ct['max_blocked_us'] == 0
              and len(ct['windows']) == 2 and all(w['valid'] and w['high'] and w['error_pct'] <= 5
              and abs(w['watts'] - 2200) <= 110 for w in ct['windows']), '2200 W nonblocking CT windows')
        if 'water' in required:
            ticks = report['water']['ticks']
            event, = (row for row in ticks if row['wet'])
            _need(event['sent'] and event['ct_pending_high'] and event['sample_count'] > 0
                  and all(row['blocked_us'] == 0 for row in ticks), 'interleaved water event')


def verify_physics(pcb: Path, parts: dict, board: dict) -> dict:
    """Run fresh experiments and retain the full evidence, limitations and risks."""
    try:
        native = parse_native_epcb2(pcb)
        modules, probes = _bindings(native, parts, board)
        report = greenfield_physics(pcb)
        _need(report['ok'] is True and report['status'] == 'PASS',
              f"physics {report['status']}: {report.get('reason', 'failed fitted experiment')}")
        _need(report['pcb_uuid'] == native.pcb_uuid and report['components'] == len(parts), 'physics PCB identity')
        _connectors(report, parts)
        _measurements(report, modules, probes)
        return report
    except (AttributeError, IndexError, KeyError, OSError, OverflowError, TypeError) as exc:
        raise ValueError(f'malformed physics evidence: {exc}') from exc
