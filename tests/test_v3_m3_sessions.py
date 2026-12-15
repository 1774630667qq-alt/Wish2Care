"""Exercise archived session evidence with no editor or registry access."""
from hashlib import sha256

import pytest

from eda_adapter.v3.sessions import session_proof
from tools.eda_boundary.native_r6_review import CLI


def _sha(text):
    return sha256(text.encode()).hexdigest()


def _registry(count):
    return dict(remaining_cli=0, unidentified=0, active_cli=count,
                external_paths_sha256=sorted(_sha(f'external-{i}') for i in range(count)))


def _report(name):
    sessions = [dict(project=name + '.eprj3', session_sha256=_sha(name + phase), origin='cli', headless=False,
                     calls=[_sha('open'), _sha(phase)], status='closed', before=_registry(before), **_registry(after))
                for phase, before, after in [('build', 1, 0), ('cold', 2, 1)]]
    return dict(version='4.1.126.e878aa07', mode='OFFLINE', app_sha256=CLI, sessions=sessions, remaining_cli=0,
                unrelated='ignored')


def test_external_windows_can_change_independently_and_only_counts_are_published():
    reports = {name: _report(name) for name in ('room-7', '客厅 1.2')}
    proof = session_proof(reports)
    assert proof == dict(ok=True, owned=4, closed=4, remaining_cli=0, projects={
        name: {'build': dict(calls=2, external_before=1, external_after=0),
               'cold': dict(calls=2, external_before=2, external_after=1)} for name in reports})
    assert session_proof(dict(reversed(reports.items()))) == proof


@pytest.mark.parametrize('name', ['', '..', '../other', 'A\\room', 'A:stream', 'NUL', 'COM1.log', 'x.', 'x\n'])
def test_project_cannot_redirect_or_alias_the_receipted_file(name):
    with pytest.raises(ValueError):
        session_proof({name: _report(name)})


@pytest.mark.parametrize('reports', [None, {}, {1: {}}, {'x': None}, {'x': {}}])
def test_incomplete_input_cannot_pass_vacuously(reports):
    with pytest.raises(ValueError):
        session_proof(reports)


@pytest.mark.parametrize('change', [dict(mode='ONLINE'), dict(version='4.1.1260.e878aa07'), dict(version=None),
                                    dict(app_sha256=_sha('other binary')), dict(remaining_cli=1),
                                    dict(remaining_cli=False), dict(sessions=None)])
def test_project_scope_is_checked_even_for_valid_sessions(change):
    with pytest.raises(ValueError):
        session_proof({'x': {**_report('x'), **change}})


@pytest.mark.parametrize('defect', ['missing', 'extra', 'warm_reused', 'other_project_reused'])
def test_build_and_cold_require_two_globally_distinct_sessions(defect):
    x, y = _report('x'), _report('y')
    rows = y['sessions']
    if defect == 'missing':
        rows.pop()
    elif defect == 'extra':
        rows.append({**rows[0], 'session_sha256': _sha('extra')})
    else:
        original = rows[0] if defect == 'warm_reused' else x['sessions'][0]
        rows[1]['session_sha256'] = original['session_sha256']
    with pytest.raises(ValueError):
        session_proof({'x': x, 'y': y})


@pytest.mark.parametrize('change', [dict(project='other.eprj3'), dict(project='tmp/x.eprj3'), dict(origin='user'),
                                    dict(status='alive'), dict(headless=True), dict(headless=0),
                                    dict(session_sha256='a' * 63), dict(session_sha256=[]), dict(calls=[]),
                                    dict(calls=_sha('string')), dict(calls=[_sha('first'), 'z' * 64]),
                                    dict(sessionId='private'), dict(before=None)])
def test_invalid_ownership_call_or_unredacted_session_fails(change):
    report = _report('x')
    report['sessions'][0].update(change)
    with pytest.raises(ValueError) as exc:
        session_proof({'x': report})
    assert 'private' not in str(exc.value)


@pytest.mark.parametrize('when', ['before', 'after'])
@pytest.mark.parametrize('change', [dict(active_cli=0), dict(active_cli=True), dict(remaining_cli=False),
                                    dict(active_cli=2, remaining_cli=1), dict(active_cli=2, unidentified=1),
                                    dict(external_paths_sha256=['private']), dict(path='private'),
                                    dict(active_cli=2, external_paths_sha256=['f' * 64, '0' * 64])])
def test_registry_requires_accounted_external_sessions_only(when, change):
    report = _report('x')
    snapshot = report['sessions'][0]['before'] if when == 'before' else report['sessions'][1]
    snapshot.update(change)
    with pytest.raises(ValueError) as exc:
        session_proof({'x': report})
    assert 'private' not in str(exc.value)
