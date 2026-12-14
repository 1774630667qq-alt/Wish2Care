"""Adversarial M1 evidence checks using small, real compiler outputs."""
from dataclasses import replace
import json

import pytest

from wish2care.v3 import qualification as gate
from wish2care.v3.benchmarks import BENCHMARK_TEXTS
from wish2care.v3.firmware_gen_v3 import generate_family_firmware
from wish2care.v3.intent import compile_intent
from wish2care.v3.synthesizer import synthesize_family


@pytest.fixture(scope='module')
def baseline():
    return {k: synthesize_family(BENCHMARK_TEXTS[k]) for k in ('T1', 'T2')}


def test_unseen_receipt_identifies_its_actual_sensor_and_destination():
    witness = gate._unseen()
    intent = compile_intent(witness['text'])
    assert set(intent.zones) == set(witness['sites']) == {'hallway', 'kitchen'}
    leak, = (r for r in intent.requirements if r.capability == 'water_leak')
    assert witness['links'] == [{'source': leak.zone, 'target': leak.response_zone, 'protocol': 'ESP-NOW'}]
    assert 'WATER_ADC' in witness['gpio'][leak.zone] and 'ACK_BTN' in witness['gpio'][leak.response_zone]


def test_partial_report_does_not_pass_either_gate(baseline, tmp_path):
    for result in (gate.verify_quotes(baseline), gate.verify_synthesis({'ok': True, 'families': baseline}, tmp_path)):
        assert not json.loads(json.dumps(result, allow_nan=False))['ok']


@pytest.mark.parametrize(('label', 'text', 'role', 'delta', 'target', 'binding', 'count'), [
    ('T1', BENCHMARK_TEXTS['T1'] + '增加第二路拉绳。', 'EOLR_ADC_2', 1, 'host.c', 'eolr[1]', 3),
    ('T2', BENCHMARK_TEXTS['T2'].replace('振动提醒', ''), 'VIB_DRIVE', -1, 'bedside/main.cpp',
     'pinMode(PIN_VIB_DRIVE, OUTPUT);', -4),
])
def test_delta_requires_functional_source_not_only_changed_hashes(
        baseline, tmp_path, label, text, role, delta, target, binding, count):
    base = baseline[label]
    changed = synthesize_family(text)
    sources = []
    for directory, ir, wish in [('before', base, BENCHMARK_TEXTS[label]), ('after', changed, text)]:
        intent = gate._benchmark_intent(label) if directory == 'before' else compile_intent(wish)
        gate._solution(ir, intent, set(intent.zones))
        root = tmp_path / directory
        generate_family_firmware(ir, root)
        sources.append(gate._sources(root, ir))
    result = gate._delta(base, changed, *sources, role, delta)
    assert result['placement_delta'] == count and result['gpio_delta'] == delta
    assert result['changed_sha256_lf'][target][0] != result['changed_sha256_lf'][target][1]
    assert result['build_id_sha256_lf'].keys() == {b['zone'] + '/build_id.h' for b in base['boards']}
    assert all(old != new for old, new in result['build_id_sha256_lf'].values())
    # Preserve the new pin and module table while removing its actual use.
    active = sources[int(delta > 0)]
    active[target] = active[target].replace(binding, 'eolr[0]' if delta > 0 else '')
    with pytest.raises(ValueError, match='functional source'):
        gate._delta(base, changed, *sources, role, delta)


def test_wireless_project_rejects_residual_wired_code_and_reassigned_adc(baseline, tmp_path):
    ir = baseline['T2']
    generate_family_firmware(ir, tmp_path)
    with (tmp_path / 'bathroom/main.cpp').open('a', encoding='utf-8') as file:
        file.write('void stale() { Serial2.flush(); }\n')
    with pytest.raises(ValueError, match='wireless firmware residue'):
        gate._sources(tmp_path, ir)
    bedside = next(b for b in ir['boards'] if b['zone'] == 'bedside')
    with pytest.raises(ValueError, match='USB protection'):
        gate._resources(dict(bedside, usb_hold_ma_at_40c=1000))
    wet = next(b for b in ir['boards'] if b['zone'] == 'bathroom')
    modules = [dict(m, gpio={'WATER_ADC': 23}) if 'WATER_ADC' in m['gpio'] else m for m in wet['modules']]
    with pytest.raises(ValueError, match='WATER_ADC'):
        gate._resources(dict(wet, modules=modules, gpio={**wet['gpio'], 'WATER_ADC': 23}))


def test_bom_rejects_same_price_wrong_owner_and_float_quantity(baseline):
    ir = baseline['T1']
    rows = ir['bom']
    first, second = (next(i for i, row in enumerate(rows) if row['catalog_id'] == part)
                     for part in ('led_red_0603', 'sw_tactile_smd'))
    moved = list(rows)
    for a, b in ((first, second), (second, first)):
        moved[a] = dict(rows[a], instance_id=rows[b]['instance_id'])
    with pytest.raises((ValueError, KeyError)):
        list(gate._bom(dict(ir, bom=moved)))
    with pytest.raises(ValueError, match='quantity'):
        list(gate._bom(dict(ir, bom=[dict(rows[0], quantity=float(rows[0]['quantity'])), *rows[1:]])))


def test_changeover_union_order_rounding_and_display_fields():
    ir = synthesize_family(replace(compile_intent(BENCHMARK_TEXTS['T2']), order_quantity=7))
    pricing = ir['pricing']
    parts = list(gate._bom(ir))
    single = sum(p.quantity * p.unit_fen for p in parts)
    batch = sum(p.quantity * p.batch10_fen for p in parts)
    extended = {p.lcsc_id for p in parts if p.library_class == 'Extended Part'}
    args = 2, 7, single, batch, extended
    result = gate._amounts(pricing, *args)
    assert result['order_unit_fen'] * 7 > result['order_total_fen']
    for patch in (
        {'order_unit_fen': result['order_total_fen'] // 7},
        {'changeovers': [*pricing['changeovers'], pricing['changeovers'][0]]},
        {'pcba_first_article_rmb': pricing['pcba_first_article_rmb'] - 0.01},
        {'pcba_batch10_unit_fen': float(pricing['pcba_batch10_unit_fen'])},
        {'bom_unit_fen': batch},
    ):
        with pytest.raises(ValueError):
            gate._amounts({**pricing, **patch}, *args)
    with pytest.raises(ValueError, match='estimate scope'):
        gate._quote(dict(ir, pricing=dict(pricing, estimate=False)), {}, {}, 7)


def test_missing_library_cannot_be_substituted_by_bom_self_attestation(baseline, monkeypatch, tmp_path):
    missing = tmp_path / 'absent.elib'
    monkeypatch.setattr(gate, 'DEFAULT_ELIB', missing)
    result = gate.verify_quotes({**baseline, 'T3': baseline['T1'], 'T4': baseline['T2']})
    assert result['status'] == 'BLOCKED' and not result['ok'] and not missing.exists()


def test_false_unsat_reason_and_wrong_relaxed_cost_are_rejected(baseline):
    failures = {
        'budget': synthesize_family(replace(compile_intent(BENCHMARK_TEXTS['T1']), budget_rmb_max=50)),
        'adc1': synthesize_family('单板床头8路ADC1模拟通道'),
        'autonomy': synthesize_family(replace(compile_intent(BENCHMARK_TEXTS['T2']), battery_autonomy_days_min=5000)),
    }
    failures['adc1']['unsat_core'].append('installation_zones')
    verified = gate._conflicts(failures, baseline)
    assert verified['autonomy']['minimum_feasible_cost'] == baseline['T2']['pricing']['order_unit_rmb']
    for patch in ({'unsat_core': ['adc1_channels_min']}, {'minimum_feasible_cost': 0.01}):
        with pytest.raises(ValueError, match='adc1'):
            gate._conflicts({**failures, 'adc1': {**failures['adc1'], **patch}}, baseline)
