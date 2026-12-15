"""D2/D3 physical changes and the two external button wiring choices."""
from itertools import product
import math

import pytest

from wish2care.v3.physical_faults import mutated_board
from wish2care.v3.physics_extractor import Blocked, board_path, extract
from wish2care.v3.sense_model import corner_voltages, sense_trace


@pytest.fixture(scope='module')
def hub():
    return extract(board_path(1))


def test_loaded_bias_ct_cycle_and_simultaneous_button(hub):
    trace = sense_trace(hub, stop_us=180_000, watts=2200, loops=[(0, 'ARMED'), (2000, 'PANIC')])
    assert trace.at(1999)['eolr'] == pytest.approx(1.344, abs=.002)
    assert trace.at(2000)['eolr'] == pytest.approx(.736, abs=.002)
    first = [trace.at(t) for t in range(0, 20_000, 1250)]
    for t in range(20_000, 180_001, 1250):
        sample = trace.at(t)
        for key in ('lo', 'hi', 'vref'):
            assert sample[key] == pytest.approx(first[t % 20_000 // 1250][key], abs=.001)
    assert min(p['lo'] for p in first) < .15 and max(p['lo'] for p in first) > 3.2
    assert min(p['vref'] for p in first) < 1.1 and max(p['vref'] for p in first) > 1.65
    assert all(.15 < p['hi'] < 2.45 for p in first)
    # Independently check KCL at the fundamental: subtract loaded reference,
    # then remove the measured channel's 4.7k/100n low-pass transfer function.
    omega = 2 * math.pi * 50
    signal = sum((p['hi'] * (1 + 1j * omega * 470e-6) - p['vref']) *
                 complex(math.cos(omega * i / 800), -math.sin(omega * i / 800))
                 for i, p in enumerate(first))
    assert abs(signal) * math.sqrt(2) / 16 == pytest.approx(.5, abs=.002)


def test_fitted_feedback_changes_both_adc_outputs(hub):
    # At this current the fitted amplifier clips, but the 10k feedback part
    # keeps LO in the linear region and changes the load on the shared bias.
    kwargs = dict(stop_us=10_000, watts=900, loops=[(0, 'OPEN')])
    baseline = sense_trace(hub, **kwargs).at(5000)
    with mutated_board(hub.path, fault='R17=C25804') as path:
        changed = sense_trace(extract(path), **kwargs).at(5000)
    assert baseline['lo'] - changed['lo'] > .2
    assert changed['hi'] - baseline['hi'] > .06
    assert changed['eolr'] == pytest.approx(baseline['eolr'], abs=1e-6)


def test_distinct_connector_pins_and_no_pager_loop(hub):
    with mutated_board(hub.path, fault='R24=C25804') as path:
        changed = extract(path)
        kwargs = dict(stop_us=4000, loops=[(0, 'OPEN'), (1000, 'PANIC')], parallel=True)
        first = sense_trace(changed, **kwargs)
        second = sense_trace(changed, loop_net='EOLR2_ADC', **kwargs)
    assert first.at(0)['eolr'] == pytest.approx(2.269, abs=.001)
    assert first.at(1001)['eolr'] == pytest.approx(.602, abs=.002)
    assert second.at(0)['eolr'] == pytest.approx(1.65, abs=.001)
    assert second.at(1001)['eolr'] < first.at(1001)['eolr']
    with pytest.raises(Blocked):
        corner_voltages(extract(board_path(3)))


def test_zero_stimulus_including_contact_transitions(hub):
    trace = sense_trace(hub, stop_us=5000, supply_v=0,
                        loops=[(0, 'OPEN'), (1000, 'SHORT'), (2000, 'ARMED'), (3000, 'PANIC')])
    assert trace.max_abs_v == 0.


def test_dc_corners_match_independent_divider_and_transient(hub):
    cases = corner_voltages(hub)
    remote = {'SHORT': .01, 'PANIC': 3300, 'ARMED': 10000, 'OPEN': math.inf}
    expected = {(state, tol, 1 + a * tol, 1 + b * tol)
                for state, tol, a, b in product(remote, (.01, .05), (-1, 1), (-1, 1))}
    for row in cases:
        state, up, down = row['state'], row['up_scale'], row['down_scale']
        expected.remove((state, row['tolerance'], up, down))
        mv = 3300 / (1 + 10_000 * up * (1 / (22_000 * down) + 1 / remote[state]))
        assert row['mv'] == pytest.approx(mv, abs=.2)
    assert not expected
    trace = sense_trace(hub, stop_us=4000, loops=[(i * 1000, state) for i, state in enumerate(remote)],
                        scales=(1.05, .95))
    for i, state in enumerate(remote):
        case, = (c for c in cases if c['state'] == state and (c['up_scale'], c['down_scale']) == (1.05, .95))
        assert trace.at(i * 1000 + 500)['eolr'] * 1000 == pytest.approx(case['mv'], abs=.001)
