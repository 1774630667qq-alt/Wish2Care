"""Cross-check the fitted board against fresh M2 evidence and stale PASS flags."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from eda_adapter.v3.netlist import board_parts
from eda_adapter.v3.physics_proof import _measurements, verify_physics


_ARCHIVE = Path(__file__).resolve().parents[1] / 'artifacts/v3/043-m3-native-macro-cad'


def _board(project, zone):
    ir = json.loads((_ARCHIVE / 'evidence' / project / 'family.json').read_bytes())
    board, = (b for b in ir['boards'] if b['board_id'] == zone)
    path, = (_ARCHIVE / 'native' / project / 'pcb').glob('PCB*.epcb2')
    return path, board_parts(ir, zone), board


@pytest.fixture(scope='module')
def kitchen():
    path, parts, board = _board('t4_kitchen', 'kitchen')
    report = verify_physics(path, parts, board)
    return report, {m['module'] for m in board['modules']}


def test_portable_proof_keeps_the_transfer_counterexample_separate_from_the_5v_plateau(kitchen):
    report, _ = kitchen
    restored = json.loads(json.dumps(report, allow_nan=False))
    q = restored['oring']
    assert q['peak_vsys_to_vbat_ma'] <= 1 and q['unplug_window_us'][0] == q['powered_window_us'][1]
    assert restored['scope'] and restored['deck_sha256'] and restored['host']['sources_sha256_lf']
    if q['unplug_peak_ma'] > 1:
        assert restored['safety_risks'] and q['unplug_reverse_uc'] > 0


@pytest.mark.parametrize('fault, reason', [
    ('water', 'water'), ('first_window', '2200 W'), ('blocked', 'interleaved'),
    ('powered_peak', 'reverse current'), ('clamped', 'TVS'), ('wrong_pad', 'GPIO'),
])
def test_pass_flags_cannot_cover_an_omission_or_out_of_bounds_measurement(kitchen, fault, reason):
    original, modules = kitchen
    damaged = deepcopy(original)
    if fault == 'water':
        del damaged['water']
    elif fault == 'first_window':
        damaged['ct']['windows'][0]['watts'] = 2089
    elif fault == 'blocked':
        damaged['water']['ticks'][0]['blocked_us'] = 1
    elif fault == 'powered_peak':
        damaged['oring']['peak_vsys_to_vbat_ma'] = 1.001
    elif fault == 'clamped':
        damaged['input_protection']['fitted_v'] = .8013
    elif fault == 'wrong_pad':
        damaged['pads']['WATER_ADC'] = damaged['pads']['BAT_ADC']
    with pytest.raises(ValueError, match=reason):
        _measurements(damaged, modules, original['gpios'])


def test_swapped_outputs_outside_the_analogue_bench_are_still_bound_to_native_pads():
    path, parts, board = _board('t1_bedside', 'bedside')
    pins = board['gpio']
    pins['BUZZER_PWM'], pins['STATUS_LED_R'] = pins['STATUS_LED_R'], pins['BUZZER_PWM']
    for module in board['modules']:
        for role in module['gpio']:
            module['gpio'][role] = pins[role]
    with pytest.raises(ValueError, match='GPIO'):
        verify_physics(path, parts, board)


def test_same_count_and_skus_cannot_hide_swapped_references():
    path, parts, board = _board('t1_bedside', 'bedside')
    fuse, = (p for p in parts.values() if p['sku'] == 'C80270')
    tvs, = (p for p in parts.values() if p['sku'] == 'C113952')
    a, b = fuse['ref'], tvs['ref']
    parts[a], parts[b] = dict(tvs, ref=a), dict(fuse, ref=b)
    with pytest.raises(ValueError, match='native physics component'):
        verify_physics(path, parts, board)
