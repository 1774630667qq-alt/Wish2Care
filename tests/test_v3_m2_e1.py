"""Shared real ngspice and C99 runs for the E1 contract and fault diagnostics."""
import json
from itertools import product

import pytest

from wish2care.v3.cosim_bridge import Host
from wish2care.v3.eolr_experiment import evaluate_loop, run_e1
from wish2care.v3.physical_faults import mutated_board
from wish2care.v3.physics_extractor import board_path, extract


@pytest.fixture(scope='module')
def host():
    with Host() as node:
        yield node


@pytest.fixture(scope='module')
def report(host):
    result = run_e1(extract(board_path(1)), host)
    return json.loads(json.dumps(result, allow_nan=False))


def test_open_event_requires_three_samples_after_panic(report):
    nominal = report['nominal']
    assert nominal['ok'] and nominal['counterexample'] is None
    assert nominal['actual_lcsc_id'] == 'C31850' and nominal['actual_ohm'] == 22_000
    assert nominal['measured_mv'] == pytest.approx(2268.75, abs=2)
    samples = nominal['samples']
    assert [s['stable_frames'] for s in samples] == [1, 2, 3] * 3
    assert [s['confirmed'] for s in samples] == [False] * 2 + [True] * 7
    assert [s['state'] for s in samples] == ['CARE_V3_ARMED'] * 5 + ['CARE_V3_PANIC'] * 3 + ['CARE_V3_OPEN']
    assert [s['active_events'] for s in samples] == [0] * 5 + [1] * 3 + [4]
    assert nominal['frame_events'] == nominal['pending_events'] == (1 | 4) and nominal['alarm']


def test_misstuff_masks_break_even_with_old_alarm_pending(report):
    fault = report['fault']
    assert report['ok'] and not fault['ok']
    error = report['counterexample']
    assert error == fault['counterexample']
    assert (error['board'], error['net'], error['ref']) == ('PCB1.epcb2', 'EOLR1_ADC', 'R22')
    assert (error['actual_lcsc_id'], error['actual_ohm']) == ('C25804', 10_000)
    assert error['measured_mv'] == pytest.approx(1650, abs=2)
    assert error['adc_mv'] < error['threshold_mv'] == 1800
    assert error['expected'] == 'CARE_V3_OPEN' and error['actual'] == 'CARE_V3_ARMED'
    assert error['stable_frames'] == 3 and error['confirmed']
    assert [s['active_events'] for s in fault['samples'][-3:]] == [1, 1, 0]
    assert error['pending_events'] == 1 and error['alarm']
    assert not error['frame_events'] & 4


def test_each_resistor_corner_clears_hysteresis(report):
    corners = report['corners']
    cases = corners['cases']
    thresholds = {'SHORT': (None, 300), 'PANIC': (380, 965), 'ARMED': (1020, 1800), 'OPEN': (1860, None)}
    for state, (low, high) in thresholds.items():
        group = [case for case in cases if case['state'] == state]
        assert {(c['tolerance'], c['up_scale'], c['down_scale']) for c in group} == {
            (tol, 1 + a * tol, 1 + b * tol) for tol, a, b in product((.01, .05), (-1, 1), (-1, 1))}
        for case in group:
            assert case['actual'] == 'CARE_V3_' + state and case['stable_frames'] == 3
            assert case['margin_mv'] == pytest.approx(min(abs(case['mv'] - edge)
                                                         for edge in (low, high) if edge is not None))
        assert 0 < corners['min_margin_mv'][state] == min(c['margin_mv'] for c in group)
    assert corners['ok']


def test_other_channel_pullup_reports_first_armed_misclassification(host):
    with mutated_board(board_path(1), fault='R23=C31850') as path:
        result = evaluate_loop(extract(path), host, loop_net='EOLR2_ADC')
    assert not result['ok']
    error = result['counterexample']
    assert (error['net'], error['ref'], error['actual_lcsc_id']) == ('EOLR2_ADC', 'R23', 'C31850')
    assert (error['expected'], error['actual']) == ('CARE_V3_ARMED', 'CARE_V3_PANIC')
    assert error['measured_mv'] < error['threshold_mv'] == 965
    assert error['active_events'] == 1
