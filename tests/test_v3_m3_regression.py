"""Exercise 042 §2.2 against the frozen 041 R6 report without starting an editor."""
from hashlib import sha256
import json

import pytest

from tools.eda_boundary.m3_regression import _archive, _r6_receipt, _registry_proof
from tools.verify_v3_m2 import ARCHIVE


_OUTSIDE = 'E:/independent/other-project.eprj3'


def _registry(*paths):
    rows = [dict(origin='cli', status='alive', path=path) for path in paths]
    return (json.dumps(dict(ok=True, value=rows)) + '\r\n').encode()


def _snapshot(*paths):
    return _registry_proof(_registry(*paths), 0)


def _report(active, *paths):
    report = json.loads((ARCHIVE / 'r6-14-gates.json').read_bytes())
    row = report['checks'][1]
    row['detail']['stdout_sha256'] = sha256(_registry(*(paths or ((_OUTSIDE,) if active else ())))).hexdigest()
    if active:
        report.update(ok=False, passed=13)
        row['ok'] = False
        row['detail'].update(ok=False, last_registry_active=active)
    return report


def test_clean_r6_keeps_original_result_and_requires_successful_exit():
    report = _report(0)
    receipt = _r6_receipt(report, 0, _snapshot(), _snapshot())
    assert receipt['raw_ok'] and receipt['passed'] == 14 and not receipt['external_only_exception']
    with pytest.raises(ValueError, match='inconsistent R6'):
        _r6_receipt(report, 1, _snapshot(), _snapshot())


def test_external_only_proof_keeps_the_raw_failure_and_redacts_project_names():
    other = 'E:/independent/second.eprj3'
    report = _report(2, _OUTSIDE, other)
    receipt = _r6_receipt(report, 1, _snapshot(_OUTSIDE, other), _snapshot(other, _OUTSIDE))
    assert receipt['external_only_exception'] and receipt['ok'] and receipt['raw_ok'] is False
    assert receipt['passed'] == 13 and receipt['rg02']['ok'] is False
    assert receipt['rg02']['detail']['last_registry_active'] == 2
    assert 'independent' not in json.dumps(receipt)


@pytest.mark.parametrize('other', [(), ('E:/elsewhere/replacement.eprj3',), (_OUTSIDE, 'E:/other/project.eprj3')])
def test_external_projects_can_open_close_or_change_after_the_rg02_sample(other):
    receipt = _r6_receipt(_report(1), 1, _snapshot(_OUTSIDE), _snapshot(*other))
    assert receipt['registry']['active_cli'] == 1
    assert receipt['after']['active_cli'] == len(other) and receipt['after']['remaining_cli'] == 0


@pytest.mark.parametrize('path', ['E:/Wish2Care/design.eprj3', 'D:/Wish2Care_Toolchains/tmp/a.eprj3',
                                 '', 'relative.eprj3'])
@pytest.mark.parametrize('active', [0, 1])
def test_both_boundaries_reject_local_or_unidentified_sessions_even_with_valid_rg02(path, active):
    report = _report(active)
    matching = _snapshot(_OUTSIDE) if active else _snapshot()
    with pytest.raises(ValueError, match='after: local'):
        _r6_receipt(report, active, matching, _snapshot(_OUTSIDE, path))
    with pytest.raises(ValueError, match='RG-02: local'):
        _r6_receipt(report, active, _snapshot(path), matching)


def test_same_external_paths_cannot_explain_a_different_raw_registry_digest():
    report = _report(1)
    proof = _registry_proof(_registry(_OUTSIDE).rstrip(), 0)
    with pytest.raises(ValueError, match='no matching external-only proof'):
        _r6_receipt(report, 1, proof, _snapshot(_OUTSIDE))


@pytest.mark.parametrize('exit_code, envelope', [(1, dict(ok=True, value=[])), (0, dict(ok=False, value=[])),
                                                (0, dict(ok=True, value=None)), (0, dict(ok=True, value=[{}]))])
def test_failed_or_incomplete_independent_probe_is_not_evidence(exit_code, envelope):
    with pytest.raises(ValueError, match='registry'):
        _registry_proof(json.dumps(envelope).encode(), exit_code)


@pytest.mark.parametrize('change', [dict(git_exit=1), dict(protected_git_changes=1), dict(formal_exists=True),
                                    dict(exit=1), dict(fresh_registry=False), dict(last_registry_active=0),
                                    dict(stdout_sha256=''), dict(registry_source='cached')])
def test_matching_external_registry_never_exempts_another_boundary_failure(change):
    report = _report(1)
    report['checks'][1]['detail'].update(change)
    with pytest.raises(ValueError):
        _r6_receipt(report, 1, _snapshot(_OUTSIDE), _snapshot(_OUTSIDE))


def test_matching_digest_must_account_for_every_reported_session():
    with pytest.raises(ValueError, match='registry count mismatch'):
        _r6_receipt(_report(2, _OUTSIDE), 1, _snapshot(_OUTSIDE), _snapshot())


@pytest.mark.parametrize('exit_code', [0, 2])
def test_only_the_frozen_gate_failure_exit_can_be_scoped(exit_code):
    with pytest.raises(ValueError, match='inconsistent R6'):
        _r6_receipt(_report(1), exit_code, _snapshot(_OUTSIDE), _snapshot(_OUTSIDE))


def test_an_external_session_cannot_hide_a_failed_or_missing_windows_suite():
    report = _report(1)
    report['checks'][-1]['ok'] = False
    report['checks'][-1]['detail']['ok'] = False
    with pytest.raises(ValueError, match='RG-14'):
        _r6_receipt(report, 1, _snapshot(_OUTSIDE), _snapshot(_OUTSIDE))
    report['checks'][-1] = report['checks'][-2]
    with pytest.raises(ValueError, match='incomplete R6'):
        _r6_receipt(report, 1, _snapshot(_OUTSIDE), _snapshot(_OUTSIDE))


def test_frozen_manifest_rejects_changed_bytes_and_extra_files(tmp_path):
    source = tmp_path / 'board.epcb2'
    expected = b'original\r\n'
    manifest = dict(git_commit='a' * 40, files={source.name: sha256(expected).hexdigest()})
    (tmp_path / 'sha256-manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    source.write_bytes(b'original\n')
    with pytest.raises(ValueError, match='differs from manifest'):
        _archive(tmp_path)
    source.write_bytes(expected)
    (tmp_path / 'extra.json').write_bytes(b'{}')
    with pytest.raises(ValueError, match='differs from manifest'):
        _archive(tmp_path)
