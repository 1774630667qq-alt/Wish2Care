"""Exercise both directions across ngspice, the event clock and the compiled host."""
from itertools import pairwise

import pytest

from wish2care.v3.cosim import run_e2
from wish2care.v3.cosim_bridge import Host
from wish2care.v3.extraction_controls import extraction_controls, input_polarity
from wish2care.v3.physics_extractor import board_path, extract


@pytest.fixture(scope='module')
def boards():
    return [extract(board_path(n)) for n in (1, 2, 3)]


def test_no_phantom_ports_or_power_and_designators_do_not_drive_spice(boards):
    proof = extraction_controls(*boards)
    assert proof['ok'], proof['checks']
    assert proof['loops'] == {'PCB1.epcb2': ['EOLR1_ADC', 'EOLR2_ADC'], 'PCB2.epcb2': [], 'PCB3.epcb2': []}
    assert proof['unknown']['reason'] == 'unknown_part_parameter'
    assert proof['max_sense_delta_v'] <= 1e-6 and proof['max_power_delta_v'] <= 1e-6
    assert proof['sense_v']['connected'] == pytest.approx(2, abs=.02)
    assert proof['sense_v']['cut'] == pytest.approx(0, abs=1e-9)
    assert proof['zero_max_abs_v'] == {'D1': 0, 'D2_D3': 0}
    assert proof['load_a']['buzzer'] > proof['load_a']['silent']


def test_original_tvs_polarity_does_not_qualify_for_energizing(boards):
    polarity = input_polarity(boards[0])
    assert polarity['status'] == 'BLOCKED'
    assert polarity['pad_1_cathode'] == 'GND' and polarity['pad_2_anode'] == 'VBUS_PROT'
    assert polarity['fitted_v'] < 1.5 < 4.9 < polarity['contract_v']


@pytest.fixture(scope='module')
def blackout(boards):
    with Host() as host:
        return run_e2(*boards[:2], host)


def test_blackout_does_not_reach_the_controller_early(blackout):
    detected = blackout['detected_us']
    start, end = [pair[0] for pair in blackout['stimulus']['vbus'][-2:]]
    assert start < end < detected
    cuts = {s['stop_us'] for s in blackout['segments']}
    assert {start, end, detected} <= cuts
    assert max(blackout['before']['max_vsys_error_mv'], blackout['before']['max_3v3_error_mv']) <= .001
    for actual, intervention in zip(blackout['controls'][1:], blackout['dark_controls'][1:], strict=True):
        if actual['time_us'] < detected:
            assert actual == intervention and actual['radar_gate'] and not actual['peripherals_shed']
        else:
            assert actual['peripherals_shed'] and not actual['radar_gate'] and actual['battery_pulse']
            assert actual['duty_permille'] == intervention['requested_permille'] == 120
            assert intervention['duty_permille'] == 0
    on, dark = blackout['closed'], blackout['dark']
    assert on['discharge_v_per_ms'] > dark['discharge_v_per_ms'] > 0
    assert on['load_uc'] > dark['load_uc'] > 0
    assert blackout['peak_vsys_to_vbat_a'] > 0  # Fitted Q1 has its source on VBAT.
    assert 0 < on['hold_us'] < dark['hold_us']
    assert blackout['ok'], blackout['checks']


def test_all_storage_states_cross_the_event_boundaries(blackout):
    for prior, current in pairwise(blackout['segments']):
        assert prior['stop_us'] == current['start_us']
        assert prior['final'] == current['initial'] and current['initial']
    proof = blackout['relay']
    for branch in ('storage', 'load'):
        key = branch + '_uc'
        error = 100 * abs(proof['segmented'][key] / proof['continuous'][key] - 1)
        assert error <= 1 and error == pytest.approx(proof[branch + '_error_pct'])
    assert all(abs(p['continuous_v'] - p['segmented_v']) <= .002 for p in proof['checkpoints'])
    assert proof['max_3v3_error_mv'] <= 2 and proof['max_sample_offset_us'] <= 25
