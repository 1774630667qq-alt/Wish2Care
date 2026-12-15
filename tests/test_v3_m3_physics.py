"""Physical qualification from the four delivered PCB files and a real C99 host."""
from hashlib import sha256
import json
from pathlib import Path

import pytest

from eda_adapter.v3.netlist import board_parts
from wish2care.catalog import CATALOG
from wish2care.v3.cosim import _excursion, fitted_feedback
from wish2care.v3.cosim_bridge import Host
from wish2care.v3.greenfield_physics import _ports, greenfield_physics
from wish2care.v3.native import NativeBoard
from wish2care.v3.physical_faults import mutated_board
from wish2care.v3.physical_parts import _MODELS, _RATINGS, _passive
from wish2care.v3.physics_extractor import Circuit, extract
from wish2care.v3.power_model import fitted_power
from wish2care.v3.synthesizer import synthesize_family


_NATIVE = Path(__file__).resolve().parents[1] / 'artifacts/v3/043-m3-native-macro-cad/native'


@pytest.fixture(scope='module')
def boards():
    results = {}
    for project, count in [('t1_bedside', 1), ('t2_wireless', 2), ('t4_kitchen', 1)]:
        paths = sorted((_NATIVE / project / 'pcb').glob('PCB*.epcb2'))
        assert len(paths) == count, project
        for path in paths:
            decks = {}
            result = greenfield_physics(path, decks=decks)
            assert result['ok'], result
            assert result['source_sha256'] == sha256(path.read_bytes()).hexdigest()
            assert result['deck_sha256'] == {k: sha256(v.encode()).hexdigest() for k, v in decks.items()}
            json.dumps(result, allow_nan=False)
            results[path] = result
    return results


def test_usb_protection_and_measured_harness_pitch(boards):
    assert sum('input_protection' in result for result in boards.values()) == 3
    for result in boards.values():
        assert result['connectors']
        for harness in result['connectors']:
            pitches = harness['pitch_mm']
            assert len(pitches) == {'C64520': 1, 'C161860': 2, 'C161861': 3, 'C146128': 4}[harness['lcsc_id']]
            expected = 2.54 if harness['lcsc_id'] == 'C146128' else 2.5
            assert pitches == pytest.approx([expected] * len(pitches), abs=.01)
        if 'input_protection' in result:
            tvs, ptc, switch = result['input_protection'], result['ptc'], result['oring']
            assert ptc['lcsc_id'] == 'C80270' and ptc['hold_a'] == 1 and ptc['ri_min_ohm'] == .06
            assert tvs['status'] == 'PASS' and tvs['fitted_v'] >= 4.95
            assert (tvs['pad_1_cathode'], tvs['pad_2_anode']) == ('VBUS_PROT', 'GND')
            assert (switch['source'], switch['drain']) == ('VSYS', 'VBAT')
            assert switch['peak_vsys_to_vbat_ma'] <= 1 and switch['samples_at_5v'] > 1
            start, end = switch['unplug_window_us']
            assert start == switch['powered_window_us'][1] < switch['unplug_peak_us'] <= end
            if switch['unplug_peak_ma'] > 1:
                assert switch['unplug_above_1ma_us'] > 0 and switch['unplug_reverse_uc'] > 0
                assert result['safety_risks']


def test_both_single_loops_and_post_blackout_load_feedback(boards):
    bedside = {path.parents[1].name: r for path, r in boards.items() if 'eolr' in r}
    assert set(bedside) == {'t1_bedside', 't2_wireless'}
    for result in bedside.values():
        channel, = result['eolr']['channels']
        assert [row['state'] for row in channel['samples'][2::3]] == [
            'CARE_V3_ARMED', 'CARE_V3_PANIC', 'CARE_V3_OPEN', 'CARE_V3_SHORT']
        before, after = result['ups']['ticks']
        assert before['vbus_mv'] >= result['host']['thresholds_mv']['VBUS'] > after['vbus_mv']
        assert not before['pwm'] and after['pwm'] == 120
        assert result['ups']['load_uc'] > result['ups']['dark_load_uc'] > 0
        assert result['ups']['min_rail_v'] < result['ups']['dark_min_rail_v']
        assert 'ct' not in result and 'radar' not in result


def test_bathroom_battery_and_gpio_isolation(boards):
    wet, = [r for p, r in boards.items() if p.parents[1].name == 't2_wireless' and 'radar' in r]
    assert not {'oring', 'input_protection', 'ct', 'ups'}.intersection(wet)
    assert wet['water']['ok']
    for tick in wet['battery']['readings']:
        assert tick['battery_mv'] == pytest.approx(tick['cell_v'] * 1000, abs=10)
        assert tick['radar'] and not tick['battery_pulse']
    radar = wet['radar']
    assert 3 <= radar['on_v'] <= 3.6 and radar['on_ma'] > 180
    assert radar['off_v'] < .01 and radar['off_ua'] < 1
    if radar['enable_min_rail_v'] < 3:
        assert wet['safety_risks'] and radar['enable_below_3v_us'] > 0
        assert radar['ticks'][-1]['independent_restart']


@pytest.fixture(scope='module')
def power_host():
    with Host() as host:
        yield host


def _entryway_radar(lamp, *, cell_contact=.01):
    """Solver bench only. M1 pin map and catalog ratings, 10 mΩ nominal contacts, no routed-board claim."""
    capabilities = ['radar_presence', 'night_light'] if lamp else ['radar_presence']
    ir = synthesize_family({'requirements': [{'zone': 'entryway', 'capability': cap} for cap in capabilities]})
    assert ir['status'] == 'sat'
    node, = ir['boards']
    assert node['usb_input_peak_ma'] <= node['usb_hold_ma_at_40c']
    parts, contacts = {}, {}
    for ref, part in board_parts(ir, node['board_id']).items():
        sku, pins = part['sku'], part['pins']
        kind, _ = _MODELS[sku]
        value = None
        if kind in ('R', 'C'):
            nominal = CATALOG[part['catalog_id']]['name'].split()[0].replace('R', 'Ω')
            value = _passive(kind, nominal)
        parts[ref] = dict(id=ref, ref=ref, lcsc_id=sku, kind=kind, pin_nets=pins, value_si=value,
                          source={'attributes': _RATINGS.get(sku, {})})
        for pin, net in pins.items():
            contacts[ref, pin] = dict(ref=ref, pin=pin, net=net, ohm=.01 if net else None)
    cell, = (ref for ref, p in parts.items() if p['kind'] == 'CONNECTOR' and p['pin_nets'].get('1') == 'VBAT')
    contacts[cell, '1']['ohm'] = cell_contact
    board = NativeBoard('entryway', 'entryway', parts, contacts, [], [], [], [], [], {}, {})
    return Circuit(Path('entryway'), board, parts, list(contacts.values()))


@pytest.mark.parametrize('lamp', [False, True])
def test_usb_radar_sheds_on_vbus_loss_and_reports_inrush(lamp, power_host):
    circuit = _entryway_radar(lamp)
    report = fitted_feedback(circuit, power_host, *_ports(circuit), {})
    radar, ups, switch = report['radar'], report['ups'], report['oring']
    powered, lost = radar['ticks']
    assert powered['vbus_mv'] >= power_host.thresholds['VBUS'] > lost['vbus_mv']
    assert powered['radar'] and not powered['shed'] and lost['shed'] and not lost['radar']
    assert radar['ok'] and 3 <= radar['on_v'] <= 3.6 and radar['on_ma'] > 180
    assert radar['off_ua'] < 1 and radar['off_v'] < .01
    assert switch['ok'] and switch['peak_vsys_to_vbat_ma'] <= 1 < switch['unplug_peak_ma']
    assert switch['unplug_above_1ma_us'] > 0 and switch['unplug_reverse_uc'] > 0
    assert any('into the cell' in risk for risk in report['safety_risks'])
    assert report['battery']['ok'] and ups['checks']['discharging']
    assert radar['enable_min_rail_v'] < 3 and radar['enable_below_3v_us'] > 0
    assert switch['unplug_min_rail_v'] >= 3 and ups['backup_min_rail_v'] >= 3
    assert lost['independent_restart'] and not ups['checks']['alive'] and not ups['ok']
    assert any('inrush' in risk for risk in report['safety_risks'])
    if lamp:
        assert lost['pwm'] == 120 and ups['load_uc'] > ups['dark_load_uc'] > 0
        assert ups['dark_min_rail_v'] - ups['min_rail_v'] > .001


@pytest.mark.parametrize('cell_contact', [.01, 20.])
def test_usb_radar_backup_after_reduced_switch_charge(cell_contact, power_host):
    circuit = _entryway_radar(False, cell_contact=cell_contact)
    # Counterfactual smaller reservoir. Keep the same peak-current load and C policy.
    circuit.between('C', '3V3_RADAR_SW', 'RADAR_RETURN')['value_si'] = 1e-6
    report = fitted_feedback(circuit, power_host, *_ports(circuit), {})
    radar, ups = report['radar'], report['ups']
    assert radar['enable_min_rail_v'] >= 3 and not ups['ticks'][1]['independent_restart']
    assert radar['ok'] and radar['on_ma'] > 180 and radar['off_ua'] < 1
    if cell_contact == .01:
        assert ups['ok'] and ups['backup_below_3v_us'] == 0
    else:
        assert not ups['ok'] and not ups['checks']['alive']
        assert ups['backup_min_rail_v'] < 3 and ups['backup_below_3v_us'] > 0
        assert any('backup' in risk for risk in report['safety_risks'])


def test_kitchen_wet_event_during_nonblocking_high_range(boards):
    kitchen, = [r for p, r in boards.items() if p.parents[1].name == 't4_kitchen']
    rows = kitchen['water']['ticks']
    event, = [row for row in rows if row['wet']]
    assert event['sent'] and event['ct_pending_high'] and event['sample_count'] > 0
    assert rows[-1]['latched'] and not rows[-1]['wet']
    assert all(tick['blocked_us'] == 0 for tick in rows)
    for window in kitchen['ct']['windows']:
        assert window['high'] and window['valid'] and window['watts'] == pytest.approx(2200, rel=.05)


def test_open_vbus_adc_cannot_hide_behind_other_qualified_modules(boards):
    path, = [p for p in boards if p.parents[1].name == 't1_bedside']
    with mutated_board(path, cut=True) as fault:
        result = greenfield_physics(fault)
    assert not result['ok'] and result['status'] == 'BLOCKED'
    assert result['reason'] in {'open_net', 'unresolved_mcu_pad'}


def test_reversing_fitted_oring_pmos_exposes_the_body_diode(boards):
    path, = [p for p in boards if p.parents[1].name == 't1_bedside']
    circuit = extract(path)
    pads, _ = _ports(circuit)
    # Swap the device terminals in the solver only. The same two copper
    # branches still contribute to their combined series resistance.
    pins = circuit.one('PMOS', {'1': 'OR_GATE'})['pin_nets']
    pins['2'], pins['3'] = pins['3'], pins['2']
    commands = [dict(time_us=0, duty_permille=0, buzzer=False, radar_gate=False,
                     battery_pulse=False, battery_gate=False)]
    fault, _, _ = fitted_power(circuit, pads, commands, 0, 2000, vbus=[(0, 0.), (500, 5.)],
                               battery_v=3.8, radar_ohm=None)
    assert fault['vbus'][-1] == pytest.approx(5.) and fault['reverse_a'][-1] > .1


def test_sub_tick_brownout_interpolates_crossing_times():
    wave = {'us': [0., 1., 4., 6.], 'rail': [3.3, 2.7, 2.9, 3.3]}
    duration, deficit = _excursion(wave, 'rail', 3., below=True)
    assert duration == pytest.approx(4.)
    assert deficit == pytest.approx(.7)


def test_fitted_host_does_not_invent_usb_or_a_battery_switch():
    with Host() as host:
        host.reset(pins={'BAT_ADC': 36, 'WATER_ADC': 33, 'MMWAVE_OUT': 25, 'MMWAVE_PWR_GATE': 19})
        first = host.tick(0, battery_mv=1875, water_mv=1000)
        wet = host.tick(10_000, battery_mv=1832, water_mv=1001)
        assert first['battery_mv'] == 3750 and wet['battery_mv'] == 3664
        assert not first['active_events'] and wet['frame_events'] == host.proof['water_event']
        assert all(t['radar_gate'] and not t['peripherals_shed'] and not t['battery_pulse'] for t in (first, wet))
        with pytest.raises(ValueError, match='GPIO'):
            host.reset(pins={'BAT_ADC': 36, 'WATER_ADC': 36})
