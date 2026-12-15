"""The public command distinguishes an expected negative control from an injected failure."""
from hashlib import sha256
import json
import sys

import pytest

from wish2care.cli import main


def invoke(monkeypatch, capsys, dest, *args):
    monkeypatch.setattr(sys, 'argv', ['wish2care', 'cosim-verify', '--output-dir', str(dest), *args])
    code = main()
    result = json.loads(capsys.readouterr().out)
    assert json.loads((dest / 'cosim.json').read_bytes()) == result
    return code, result


def test_healthy_cli_includes_an_expected_intercept_and_replayable_decks(monkeypatch, capsys, tmp_path):
    dest = tmp_path / 'control'
    code, report = invoke(monkeypatch, capsys, dest, '--experiment', 'E1')
    assert code == 0 and report['status'] == 'PASS'
    e1 = report['experiments']['E1']
    assert e1['nominal']['ok'] and not e1['fault']['ok'] and e1['counterexample']['active_events'] == 0
    assert report['decks']['E1-fault.cir'] != report['decks']['E1-nominal.cir']
    for key, digest in report['decks'].items():
        assert sha256((dest / 'decks' / key).read_bytes()).hexdigest() == digest


@pytest.mark.parametrize(('ref','channel'), [('R22', 'EOLR1_ADC'), ('R24', 'EOLR2_ADC')])
def test_injected_open_fault_exits_two_even_with_a_pending_panic(ref, channel, monkeypatch, capsys, tmp_path):
    code, result = invoke(monkeypatch, capsys, tmp_path / 'injection', '--experiment', 'E1', '--fault', ref + '=C25804')
    assert code == 2 and result['status'] == 'FAIL'
    failure = result['experiments']['E1']['counterexample']
    assert failure['ref'] == ref and failure['net'] == channel
    assert failure['actual'] == 'CARE_V3_ARMED' and failure['expected'] == 'CARE_V3_OPEN'
    assert failure['active_events'] == 0 and failure['pending_events'] and failure['threshold_mv'] == 1800


def test_unknown_parameter_cannot_be_reported_as_a_valid_comparison(monkeypatch, capsys, tmp_path):
    code, result = invoke(monkeypatch, capsys, tmp_path / 'invalid', '--fault', 'R22=C999999999')
    assert code == 2 and result['status'] == 'BLOCKED'
    assert result['reason'] == 'unknown_part_parameter' and result['detail']['lcsc_id'] == 'C999999999'
