"""Observable contracts of the V3 multiboard optimizer."""
from dataclasses import replace
from decimal import Decimal
import json

import pytest

from wish2care.v3.benchmarks import BENCHMARK_TEXTS
from wish2care.v3.intent import compile_intent
from wish2care.v3.synthesizer import synthesize_family, synthesize_qualification


@pytest.fixture(scope='module')
def report():
    return synthesize_qualification()


def _board(ir, zone):
    return next(board for board in ir['boards'] if board['zone'] == zone)


def test_benchmarks_use_real_node_resources(report):
    families = report['families']
    assert {key: len(ir['boards']) for key, ir in families.items()} == {'T1': 1, 'T2': 2, 'T3': 3, 'T4': 4}
    assert families['T1']['pricing']['pcba_batch10_unit_fen'] <= 16000
    assert not families['T1']['links']
    assert {'NIGHT_LIGHT_PWM', 'ACK_BTN', 'STATUS_LED_R', 'BUZZER_PWM', 'EOLR_ADC', 'VBUS_SENSE_ADC', 'BAT_ADC'} <= set(
        _board(families['T1'], 'bedside')['gpio'])
    wet = families['T2']
    assert {b['zone'] for b in wet['boards']} == {'bedside', 'bathroom'}
    assert _board(wet, 'bathroom')['estimated_autonomy_days'] >= 180
    assert _board(wet, 'bathroom')['usb_input_peak_ma'] is None
    assert {link['protocol'] for link in wet['links']} == {'ESP-NOW'}
    assert not {'C8963', 'C22787', 'C128989'} & {row['lcsc_id'] for row in wet['bom']}
    assert not {'RS485Endpoint', 'DualRangeCT'} & {r['module'] for r in wet['firmware_requests']}
    for key in ('T3', 'T4'):
        ir = families[key]
        assert {link['protocol'] for link in ir['links']} == {'ESP-NOW', 'RS-485'}
        bedside = _board(ir, 'bedside')
        assert 500 < bedside['peak_ma'] < bedside['usb_input_peak_ma'] <= bedside['usb_hold_ma_at_40c'] == 820
        assert any(row['board_id'] == 'bedside' and row['lcsc_id'] == 'C80270' for row in ir['bom'])
        for board in ir['boards']:
            if 'CT_LO_ADC' in board['gpio']:
                assert {'source': 'bathroom', 'target': board['zone'], 'protocol': 'ESP-NOW'} in ir['links']
        assert {'CT_HI_ADC', 'CT_LO_ADC', 'EOLR_ADC', 'EOLR_ADC_2'} <= set(_board(ir, 'whole_home')['gpio'])
        assert {row['node_id'] for row in ir['heartbeat_leases']} == {board['node_id'] for board in ir['boards']}
        assert all((l['lease_ms'], l['heartbeat_ms'], l['recovery_frames']) == (30000, 10000, 2)
                   for l in ir['heartbeat_leases'])
    assert {'CT_HI_ADC', 'CT_LO_ADC', 'WATER_ADC'} <= set(_board(families['T4'], 'kitchen')['gpio'])
    assert report['ok']


def test_equal_cost_guide_locations_produce_reproducible_firmware(report):
    expected = report['families']['T4']
    repeated = synthesize_family(BENCHMARK_TEXTS['T4'])
    assert repeated['firmware_requests'] == expected['firmware_requests']
    assert 'NIGHT_LIGHT_PWM' in _board(repeated, 'bedside')['gpio']


def test_recomputable_shared_sku_pricing(report):
    for ir in report['families'].values():
        assert json.loads(json.dumps(ir, allow_nan=False)) == ir
        p = ir['pricing']
        single = sum(row['unit_fen'] * row['quantity'] for row in ir['bom'])
        batch = sum(row['batch10_fen'] * row['quantity'] for row in ir['bom'])
        extended = {row['lcsc_id'] for row in ir['bom'] if row['library_class'] == 'Extended Part'}
        assert sorted(extended) == sorted(row['lcsc_id'] for row in p['changeovers'])
        assert p['changeover_fen'] == 2000 * len(extended)
        assembly = len(ir['boards']) * 3000
        assert p['bom_unit_fen'] == single
        assert p['pcba_first_article_fen'] == single + assembly + p['changeover_fen']
        assert p['pcba_batch10_total_fen'] == 10 * (batch + assembly) + p['changeover_fen']
        assert Decimal(str(p['pcba_batch10_unit_rmb'])) * 1000 == p['pcba_batch10_total_fen']
        assert p['batch10_estimate'] is True


def test_xh_offer_tiers_and_harness_variants_across_nodes(report):
    for label, ir in report['families'].items():
        rows = ir['bom']
        assert not {'C146125', 'C146126', 'C146127'} & {row['lcsc_id'] for row in rows}
        headers = [r for r in rows if r['lcsc_id'] == 'C161861']
        assert [(r['board_id'], r['quantity']) for r in headers] == [(b['board_id'], 1) for b in ir['boards']]
        assert all((r['unit_fen'], r['batch10_fen']) == (120, 96) for r in headers)
        assert sum(r['quantity'] for r in rows if r['lcsc_id'] == 'C161860') == (2 if label in ('T3', 'T4') else 0)
        assert sum(r['quantity'] for r in rows if r['lcsc_id'] == 'C146128') == (0 if label == 'T1' else 1)


def test_functional_deltas_reach_all_outputs(report):
    for base, variant, pin, delta in [('T1', 'T1_second_loop', 'EOLR_ADC_2', 1),
                                      ('T2', 'T2_no_vibration', 'VIB_DRIVE', -1)]:
        before, after = report['families'][base], report['counterfactuals'][variant]
        b, a = _board(before, 'bedside'), _board(after, 'bedside')
        assert set(b['gpio']) ^ set(a['gpio']) == {pin}
        assert len(a['modules']) - len(b['modules']) == delta
        assert len(after['firmware_requests']) - len(before['firmware_requests']) == delta
        containing = after if delta > 0 else before
        changed, = [m for m in containing['firmware_requests'] if pin in m['gpio']]
        costs = [sum(row['quantity'] for row in ir['bom']) for ir in (before, after)]
        assert costs[1] - costs[0] == delta * sum(row['quantity'] for row in containing['bom']
                                                 if row['instance_id'] == changed['instance_id'])


def test_passive_carrier_isolated_and_gpio_physically_assignable():
    result = synthesize_family({'passive_buzzer_required': True, 'requirements': [
        {'zone': 'hallway', 'capability': capability} for capability in ('alert', 'night_light', 'door_contact')]})
    board = _board(result, 'hallway')
    carriers = {m['frequency_hz']: m['ledc_timer'] for m in board['modules'] if m['frequency_hz']}
    assert carriers[2700] != carriers[5000]
    pins = board['gpio']
    assert len(set(pins.values())) == len(pins)
    assert pins['DOOR_CONTACT'] in {4, 13, 14, 25, 26, 27, 32, 33, 34, 35, 36, 39}
    for role, pin in pins.items():
        assert pin not in {0, 1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 15}
        if role.endswith('ADC'):
            assert pin in {32, 33, 34, 35, 36, 39}
        if role.endswith('PWM') or role.startswith('STATUS'):
            assert pin < 34


def test_budget_crossover_and_explicit_order_quantity(report):
    intent = compile_intent(BENCHMARK_TEXTS['T1'])
    quote = report['families']['T1']['pricing']
    amount = quote['pcba_batch10_unit_fen']
    exact = synthesize_family(replace(intent, budget_rmb_max=amount / 100))
    assert exact['status'] == 'sat'
    for changes in ({'budget_rmb_max': (amount - 1) / 100}, {'budget_rmb_max': amount / 100, 'order_quantity': 1}):
        failure = synthesize_family(replace(intent, **changes))
        assert failure['status'] == 'unsat'
        assert 'budget_rmb_max' in failure['unsat_core']
        assert failure['minimum_feasible_cost'] > changes['budget_rmb_max']


def test_physical_conflicts_are_not_silently_dropped(report):
    for key, constraint in (('adc1', 'adc1'), ('autonomy', 'battery_autonomy_days_min')):
        failure = report['conflicts'][key]
        assert failure['status'] == 'unsat'
        assert any(constraint in reason for reason in failure['unsat_core'])
        assert failure['minimum_feasible_cost'] > 0 and failure['relaxed_constraints']
    overflow = synthesize_family('床头8路拉绳监督回路')
    assert overflow['status'] == 'unsat'
    assert len(overflow['relaxed_constraints']) == 4  # USB and cell sensing use two of six ADC1 pads.
    assert overflow['minimum_feasible_cost'] > 0
    assert synthesize_family('床头摄像头')['status'] == 'blocked'
    assert synthesize_family('量子玄学感应器')['status'] == 'unrecognized_requirement'


def test_reserved_adc_pads_and_regulator_capacity():
    result = synthesize_family({'adc1_channels_min': 6, 'requirements': [
        {'zone': 'bedside', 'capability': capability}
        for capability in ('alert', 'night_light', 'vibration', 'human_ack')]})
    board = _board(result, 'bedside')
    actual = {p for r, p in board['gpio'].items() if r.endswith('ADC')}
    assert actual | set(board['reserved_gpio']) == {32, 33, 34, 35, 36, 39}
    assert not set(board['reserved_gpio']) & set(board['gpio'].values())
    assert board['peak_ma'] > 500
    assert any(m['candidate'] == 'ldo_tlv75733_1a' for m in board['modules'])


def test_other_zones_can_use_shared_controller_radio_without_duplicate_mcu():
    result = synthesize_family({'allow_wired_rs485': False, 'requirements': [
        {'zone': 'entryway', 'capability': 'door_contact', 'response_zone': 'hallway', 'confirmation': 'button'}]})
    assert {b['zone'] for b in result['boards']} == {'entryway', 'hallway'}
    assert set(_board(result, 'hallway')['gpio']) >= {'BUZZER_PWM', 'ACK_BTN'}
    assert len(result['links']) == 1 and result['links'][0]['protocol'] == 'ESP-NOW'
    assert sum(r['quantity'] for r in result['bom'] if r['lcsc_id'] == 'C328062') == 2


def test_entryway_departure_requires_both_observations_without_duplicate_switches():
    result = synthesize_family(BENCHMARK_TEXTS['T3'] + '，入户离家确认')
    node = _board(result, 'entryway')
    assert node['entryway_confirmation'] and {'DOOR_CONTACT', 'MMWAVE_OUT', 'ACK_BTN'} <= node['gpio'].keys()
    assert any(link['source'] == 'entryway' and link['target'] == 'whole_home' for link in result['links'])


def test_usb_derating_can_rule_out_a_load_that_the_regulator_accepts():
    requirements = [{'zone': 'bedside', 'capability': capability}
                    for capability in ('alert', 'vibration', 'night_light', 'radar_presence')]
    requirements.append({'zone': 'whole_home', 'capability': 'appliance_ct', 'response_zone': 'bedside'})
    radio = synthesize_family({'requirements': requirements, 'allow_wired_rs485': False})
    peak = _board(radio, 'bedside')['usb_input_peak_ma']
    # The extra SP3485 would bring the simultaneous load above the derated PPTC limit.
    assert peak <= 820 < peak + 200 <= 1000
    redundant = synthesize_family({'requirements': requirements, 'redundant_links_required': True})
    assert redundant['status'] == 'unsat' and 'usb_hold_ma:bedside' in redundant['unsat_core']
    assert not redundant['relaxed_constraints']


def test_tighter_energy_budget_switches_sensor_and_firmware_address():
    intent = compile_intent({'requirements': [{'zone': 'bathroom', 'capability': 'environment'}]})
    baseline = synthesize_family(intent)
    days = baseline['boards'][0]['estimated_autonomy_days']
    lower_bias = synthesize_family(replace(intent, battery_autonomy_days_min=days + 1))
    assert any(m['lcsc_id'] == 'C485517' for m in lower_bias['boards'][0]['modules'])
    days = lower_bias['boards'][0]['estimated_autonomy_days']
    constrained = synthesize_family(replace(intent, battery_autonomy_days_min=days + 1))
    assert constrained['boards'][0]['estimated_autonomy_days'] > days
    for ir, sku, address in [(baseline, 'C77361', '0x44'), (lower_bias, 'C77361', '0x44'),
                             (constrained, 'C82227', '0x40')]:
        request, = [r for r in ir['firmware_requests'] if r['module'] == 'EnvironmentalI2C']
        assert request['i2c_addr'] == address
        assert any(r['lcsc_id'] == sku and r['instance_id'] == request['instance_id'] for r in ir['bom'])
