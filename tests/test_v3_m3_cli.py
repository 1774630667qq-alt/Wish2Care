"""Public native CAD entry point, including the complete offline Phase 3C replay."""
import json
import sys

import pytest

from wish2care.cli import main
from wish2care.v3.benchmarks import BENCHMARK_TEXTS


def _invoke(monkeypatch, capsys, *args):
    monkeypatch.setattr(sys, 'argv', ['wish2care', 'build-native-cad', *args])
    code = main()
    return code, json.loads(capsys.readouterr().out)


@pytest.mark.parametrize('args', [
    (), (BENCHMARK_TEXTS['T1'],), ('--output', 'new'),
    (BENCHMARK_TEXTS['T1'], '--verify-archive'),
    ('--verify-archive', '-o', 'new'), ('--verify-archive', '--name', 'room'),
    ('--verify-archive', '--board', 'bedside'),
])
def test_incomplete_or_mixed_commands_are_blocked(monkeypatch, capsys, tmp_path, args):
    monkeypatch.chdir(tmp_path)
    code, report = _invoke(monkeypatch, capsys, *args)
    assert code == 2 and report['ok'] is False
    assert report['status'] == 'blocked' and report['reason']
    assert not (tmp_path / 'new').exists()


@pytest.mark.parametrize('content', [None, '{', '[]', '{}'])
def test_missing_or_invalid_family_is_never_interpreted_as_a_wish(monkeypatch, capsys, tmp_path, content):
    source = tmp_path / 'family.json'
    if content is not None:
        source.write_text(content, encoding='utf-8')
    dest = tmp_path / 'native'
    code, report = _invoke(monkeypatch, capsys, str(source), '-o', str(dest))
    assert code == 2 and report['ok'] is False
    assert report['status'] == 'blocked' and report['reason']
    assert not dest.exists()


@pytest.mark.parametrize(('wish', 'status'), [
    ('厨房自动给药', 'blocked'), ('床头夜灯和血氧检测', 'unrecognized_requirement'),
    ('单板床头8路ADC1模拟通道', 'unsat'),
])
def test_failed_wish_preserves_solver_diagnostics_without_building(monkeypatch, capsys, tmp_path, wish, status):
    dest = tmp_path / 'native'
    code, report = _invoke(monkeypatch, capsys, wish, '--output', str(dest))
    assert code == 2 and report['ok'] is False and report['status'] == status
    if status == 'unsat':
        assert any('adc1' in constraint for constraint in report['unsat_core'])
    else:
        assert report['reason']
    assert not dest.exists()


def test_compiled_family_cannot_overwrite_an_existing_directory(monkeypatch, capsys, tmp_path):
    source = tmp_path / 'solved'
    monkeypatch.setattr(sys, 'argv', ['wish2care', 'compile-system', BENCHMARK_TEXTS['T2'], '-o', str(source)])
    assert main() == 0
    solved = json.loads(capsys.readouterr().out)
    family = source / 'family.json'
    code, report = _invoke(monkeypatch, capsys, str(family), '-o', str(source), '--name', 'room',
                           '--board', 'bathroom', '--board', 'bedside')
    assert code == 2 and report['ok'] is False and report['reason']
    assert json.loads(family.read_bytes()) == solved
    assert not (source / 'native').exists()


def test_explicit_empty_archive_does_not_fall_back_to_default(monkeypatch, capsys, tmp_path):
    code, report = _invoke(monkeypatch, capsys, '--verify-archive', str(tmp_path))
    assert code == 2 and report['ok'] is False


def test_verify_archive_replays_native_delivery_offline(monkeypatch, capsys, tmp_path):
    monkeypatch.chdir(tmp_path)
    code, report = _invoke(monkeypatch, capsys, '--verify-archive')
    assert code == 0 and report['ok'] is True
    for key in ('schematics', 'parity', 'routing', 'boards', 'physics', 'sessions'):
        assert report[key]['ok'] is True
    sessions = report['sessions']
    assert sessions['owned'] == sessions['closed'] == 6
    assert sessions['remaining_cli'] == 0
