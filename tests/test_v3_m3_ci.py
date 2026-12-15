"""Offline JUnit and GitHub push evidence for V3M3-07."""
from hashlib import sha256
import json
from types import SimpleNamespace

import pytest

from tools.eda_boundary import m3_ci as ci


_HEAD = 'a' * 40
_FILES = ['test_v3_m3_archive', 'test_v3_m3_board', 'test_v3_m3_cli']
_REPLAY = 'test_verify_archive_replays_native_delivery_offline'
_NODE = 'tests/test_v3_m3_cli.py::' + _REPLAY
_REPLAY_CASE = f'<testcase classname="tests.test_v3_m3_cli" name="{_REPLAY}"/>'
_SMOKE = 'test_freerouting_dsn_to_ses_smoke'
_SKIP = ('<testcase classname="tests.test_toolchain_and_runners" name="' + _SMOKE + '">'
         '<skipped type="pytest.skip" message="FreeRouting native CLI is a Windows-only local R1 dependency"/>'
         '</testcase>')
_CASES = ('<testcase classname="tests.test_v3_m3_board.TestChecks" name="test_geometry[1]"/>'
          '<testcase classname="tests.test_v3_m3_board.TestChecks" name="test_geometry[2]"/>'
          '<testcase classname="tests.test_v3_m3_archive" name="test_reopen"/>'
          '<testcase classname="tests.test_v3_m2_bridge" name="test_bridge"/>' + _REPLAY_CASE)


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    tests = tmp_path / 'tests'
    tests.mkdir()
    for stem in [*_FILES, 'test_v3_m2_bridge']:
        (tests / f'{stem}.py').touch()
    monkeypatch.setattr(ci.m2, 'ROOT', tmp_path)
    monkeypatch.setattr(ci.m2, '_git', lambda *args: _HEAD)
    monkeypatch.setattr(ci, 'sys', SimpleNamespace(platform='linux'))
    return tmp_path / 'tests.xml'


def _report(path, cases, skipped):
    xml = (f'<testsuites><testsuite tests="{cases.count("<testcase") + 10}" failures="0" errors="0" '
           f'skipped="{skipped}">{cases}</testsuite></testsuites>').encode()
    path.write_bytes(xml)
    return sha256(xml).hexdigest()


@pytest.mark.parametrize('smoke', ['', _SKIP])
def test_junit_counts_class_methods_and_parameters_without_subtests(checkout, capsys, smoke):
    digest = _report(checkout, _CASES + smoke, int(bool(smoke)))
    ci.ci_receipt(checkout)
    line = capsys.readouterr().out
    assert line.startswith('WISH2CARE-M3-JUNIT ')
    assert json.loads(line.split(' ', 1)[1]) == dict(head=_HEAD, junit_sha256=digest, passed=5,
          skipped=[_SMOKE] if smoke else [], errors=0, failed=0, m3_passed=4, m3_files=_FILES, m3_replay=_NODE)


@pytest.mark.parametrize('cases,skipped', [
    (_CASES.replace(_REPLAY, 'test_other'), 0),
    (_CASES.replace('test_v3_m3_cli', 'test_v3_m3_cli.TestClass'), 0),
    (_CASES.replace(_REPLAY, _REPLAY + '[1]'), 0),
    (_CASES + _REPLAY_CASE, 0),
    (_CASES.replace(_REPLAY_CASE, _REPLAY_CASE.replace('/>', '><skipped/></testcase>')), 1),
    (_CASES.replace('test_v3_m3_archive', 'test_v3_m3_other'), 0),
    (_CASES.replace('test_v3_m3_archive', 'test_legacy.test_v3_m3_archive'), 0),
    (_CASES.replace('/>', '><failure/></testcase>', 1), 0),
    (_CASES.replace('/>', '><error/></testcase>', 1), 0),
    (_CASES + _SKIP.replace('test_toolchain_and_runners', 'test_v3_m3_archive'), 1),
    (_CASES + _SKIP.replace('test_toolchain_and_runners', 'test_other'), 1),
    (_CASES + _SKIP.replace(_SMOKE, 'test_other'), 1),
    (_CASES + _SKIP.replace('pytest.skip', 'pytest.xfail'), 1),
    (_CASES + _SKIP.replace('Windows-only', 'unrelated'), 1),
    (_CASES + _SKIP * 2, 2), (_CASES, 1),
])
def test_incomplete_or_skipped_junit_cannot_issue_a_receipt(checkout, cases, skipped):
    _report(checkout, cases, skipped)
    with pytest.raises(ValueError):
        ci.ci_receipt(checkout)


@pytest.fixture
def actions(checkout, monkeypatch):
    run = dict(databaseId=20, event='push', headSha=_HEAD, headBranch='main', workflowName='CI',
               status='completed', conclusion='success')
    job = dict(databaseId=31, name='test', startedAt='2026-12-15T00:00:00Z',
               completedAt='2026-12-15T00:04:00Z', conclusion='success')
    junit = dict(head=_HEAD, junit_sha256='b' * 64, passed=805, skipped=[_SMOKE], errors=0, failed=0)
    m2 = dict(junit, files=['test_v3_m2_bridge'], m2_passed=55, ngspice='45.2')
    m3 = dict(junit, m3_passed=4, m3_files=_FILES, m3_replay=_NODE)
    records = [m3]

    def gh(*args):
        if args[:3] == ('gh', 'run', 'list'):
            return json.dumps([run])
        if args[:4] == ('gh', 'run', 'view', '20'):
            return json.dumps(dict(jobs=[job]))
        if args == ('gh', 'api', f'repos/{ci.m2.REPOSITORY}/actions/jobs/31/logs'):
            return '\n'.join(['test WISH2CARE-M2-JUNIT ' + json.dumps(m2)] +
                             ['test WISH2CARE-M3-JUNIT ' + json.dumps(r) for r in records])
        raise AssertionError(args)

    monkeypatch.setattr(ci.m2, '_run', gh)
    return run, job, m2, records


def test_ubuntu_preserves_m2_proof_at_four_minute_boundary(actions):
    run, job, m2, _ = actions
    assert ci.ubuntu(_HEAD) == dict(run, job=job['databaseId'], seconds=240,
                                   pytest=dict(m2, m3_passed=4, m3_files=_FILES, m3_replay=_NODE))


@pytest.mark.parametrize('change', [dict(head='c' * 40), dict(junit_sha256='d' * 64), dict(passed=804),
                                    dict(skipped=[]), dict(errors=1), dict(failed=1), dict(m3_passed=1),
                                    dict(m3_passed=751), dict(m3_files=_FILES[:1]), dict(errors=False),
                                    dict(m3_passed=True), dict(m3_replay=True), dict(m3_replay=_REPLAY)])
def test_ubuntu_rejects_unrelated_or_incomplete_coverage(actions, change):
    actions[3][0].update(change)
    with pytest.raises(ValueError):
        ci.ubuntu(_HEAD)


@pytest.mark.parametrize('key', ['errors', 'failed', 'm2_passed'])
def test_boolean_m2_counts_cannot_authorize_m3_coverage(actions, key):
    actions[2][key] = key == 'm2_passed'
    with pytest.raises(ValueError):
        ci.ubuntu(_HEAD)


@pytest.mark.parametrize('copies', [0, 2])
def test_ubuntu_requires_one_m3_receipt_in_the_job(actions, copies):
    records = actions[3]
    records *= copies
    with pytest.raises(ValueError):
        ci.ubuntu(_HEAD)


@pytest.mark.parametrize('index,change', [(0, dict(headSha='b' * 40)), (0, dict(event='pull_request')),
                                          (0, dict(headBranch='topic')), (1, dict(conclusion='failure')),
                                          (1, dict(completedAt='2026-12-15T00:04:00.001Z'))])
def test_ubuntu_rejects_wrong_push_or_late_job(actions, index, change):
    actions[index].update(change)
    with pytest.raises(ValueError):
        ci.ubuntu(_HEAD)
