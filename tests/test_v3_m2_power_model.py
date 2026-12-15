"""D1 bench checks on real R6 copper, independent of the host scheduler."""
from bisect import bisect_left
from itertools import pairwise

import pytest

from wish2care.v3.physics_extractor import board_path, extract
from wish2care.v3.power_model import power_segment


@pytest.fixture(scope='module')
def boards():
    return extract(board_path(1)), extract(board_path(2))


def _command(t, duty=0, radar=False, pulse=False, buzzer=False):
    return dict(time_us=t, duty_permille=duty, radar_gate=radar, battery_gate=False,
                battery_pulse=pulse, buzzer=buzzer)


def _at(trace, time, field):
    return getattr(trace, field)[bisect_left(trace.us, time)]


def test_dead_sources_cannot_power_any_node_even_with_all_outputs_demanded(boards):
    trace = power_segment(*boards, 0, 600, [_command(0, 600, True, True, True)],
                          vbus=[(0, 0.)], battery_v=0., wet_battery_v=0.)
    assert trace.max_abs_v == 0.
    assert all(max(map(abs, v)) == 0. for v in (trace.load_a, trace.radar_a, trace.storage_a, trace.reverse_a))


def test_independent_wet_source_and_permanent_battery_divider(boards):
    drives = [_command(0), _command(2000, radar=True, pulse=True), _command(2200)]
    trace = power_segment(*boards, 0, 2400, drives, vbus=[(0, 0.)], battery_v=4., wet_battery_v=3.8)
    assert trace.rail[-1] > 3.2 and trace.reverse_a[-1] < -.07
    assert trace.sense[-1] == pytest.approx(0., abs=1e-8)
    assert _at(trace, 2100, 'radar_a') > .09 and abs(trace.radar_a[-1]) < 1e-8
    assert _at(trace, 2004, 'battery') == pytest.approx(trace.battery[-1], abs=.01)
    assert 1.7 < trace.battery[-1] < 2.
    isolated = power_segment(*boards, 0, 2400, drives, vbus=[(0, 0.)], battery_v=0., wet_battery_v=3.8)
    assert isolated.wet_rail[-1] > 3.2 and _at(isolated, 2100, 'radar_a') > .09
    assert max(map(abs, isolated.rail)) == 0.


def test_uic_preserves_each_capacitor_during_pwm_and_a_falling_edge(boards):
    commands = [_command(0), _command(800, 600), _command(1400, 120)]
    supply = dict(vbus=[(0, 0.), (500, 5.), (1220, 5.), (1320, 0.)], battery_v=3., wet_battery_v=3.8)
    whole = power_segment(*boards, 0, 2200, commands, **supply)
    assert _at(whole, 900, 'load_a') > .16 and _at(whole, 970, 'load_a') < .09
    assert _at(whole, 1412, 'load_a') > .15 and _at(whole, 1450, 'load_a') < .09
    assert _at(whole, 1100, 'reverse_a') > .1
    assert _at(whole, 1400, 'rail') > 3 > whole.rail[-1]
    state = None
    for start, stop in pairwise((0, 833, 1265, 1414, 2200)):
        piece = power_segment(*boards, start, stop, commands, initial=state, **supply)
        assert start < piece.us[0] and piece.us[-1] == pytest.approx(stop, abs=1e-6)
        state = piece.final
    assert state == pytest.approx(whole.final, abs=.002)
    # Independently integrate the measured reservoir current. The sense and
    # button RCs are loads, outside the VSYS + 3V3 capacitor current probe.
    hub, _ = boards
    charge = sum((t1-t0)*(a+b)/2 for (t0, t1), (a, b) in zip(pairwise(whole.us), pairwise(whole.storage_a)))
    stored = 0.
    for net in ('VSYS', '3V3'):
        caps = hub.match('C', {'1': net, '2': 'GND'})
        for index, part in enumerate(sorted(caps, key=lambda cap: cap['id'])):
            stored += part['value_si'] * whole.final[f'h_{net.lower()}_c{index}']
    assert -charge == pytest.approx(1e6*stored, rel=.002)
