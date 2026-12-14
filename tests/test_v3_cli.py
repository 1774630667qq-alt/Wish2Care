"""Compile-system must never emit deployable sources for denied or incomplete wishes."""
import json
import sys

import pytest

from wish2care.cli import main
from wish2care.v3.benchmarks import BENCHMARK_TEXTS


@pytest.mark.parametrize(('wish', 'state'), [
    ('厨房自动给药', 'blocked'), ('床头摄像头', 'blocked'),
    ('床头夜灯和血氧检测', 'unrecognized_requirement'), ('单板床头8路ADC1模拟通道', 'unsat'),
])
def test_failed_compilation_emits_no_board(wish, state, monkeypatch, capsys, tmp_path):
    dest = tmp_path / 'output'
    monkeypatch.setattr(sys, 'argv', ['wish2care', 'compile-system', wish, '-o', str(dest)])
    assert main() == 2
    assert json.loads(capsys.readouterr().out)['status'] == state
    assert not dest.exists()


def test_solved_family_preserves_pin_assignments_and_refuses_stale_tree(monkeypatch, capsys, tmp_path):
    dest = tmp_path / 'output'
    args = ['wish2care', 'compile-system', BENCHMARK_TEXTS['T1'], '-o', str(dest)]
    monkeypatch.setattr(sys, 'argv', args)
    assert main() == 0
    result = json.loads(capsys.readouterr().out)
    assert json.loads((dest / 'family.json').read_bytes()) == result
    pins = (dest / 'firmware/bedside/board_pins.h').read_text().splitlines()
    assert f"#define PIN_EOLR_ADC {result['boards'][0]['gpio']['EOLR_ADC']}" in pins
    args[2] = BENCHMARK_TEXTS['T2']
    assert main() == 2
    assert json.loads((dest / 'family.json').read_bytes()) == result
    assert not (dest / 'firmware/bathroom').exists()
