"""Offline publication checks. No Git operations, editor windows or Actions requests."""
from hashlib import sha256
import json

import pytest

from tools import verify_v3_m3 as m3


_CODE = 'a' * 40
_HEAD = 'b' * 40


def _receipts():
    files = sorted(path.stem for path in (m3.ROOT / 'tests').glob('test_v3_m3_*.py'))
    coverage = dict(m3_passed=len(files) + 2, m3_files=files,
                    m3_replay='tests/test_v3_m3_cli.py::test_verify_archive_replays_native_delivery_offline')
    windows = dict(head=_CODE, ok=True, clean=True, passed=840, tracked_files=1450, files_scanned=1450,
                   git_exit=0, returncode=0, failed=0, errors=0, skipped=0, files_matching_privacy_pattern=0,
                   files_matching_key_pattern=0, junit_sha256='c' * 64, **coverage)
    ci = dict(headSha=_CODE, event='push', headBranch='main', workflowName='CI', status='completed',
              conclusion='success', seconds=240, databaseId=201,
              pytest=dict(head=_CODE, passed=839, failed=0, errors=0,
                          skipped=['test_freerouting_dsn_to_ses_smoke'], junit_sha256='d' * 64, **coverage))
    return windows, ci


@pytest.mark.parametrize('change', [dict(head=_HEAD), dict(clean=False), dict(skipped=1), dict(failed=1),
                                    dict(errors=1), dict(files_scanned=1449), dict(files_matching_key_pattern=1),
                                    dict(files_matching_privacy_pattern=1), dict(skipped=False), dict(returncode=False),
                                    dict(files_scanned=True, tracked_files=True)])
def test_windows_receipt_cannot_hide_an_incomplete_suite_or_scan(change):
    windows, ci = _receipts()
    with pytest.raises(ValueError, match='Windows'):
        m3._platforms(_CODE, windows | change, ci)


@pytest.mark.parametrize('change', [dict(seconds=240.1), dict(seconds=0), dict(seconds=True), dict(event='pull_request'),
                                    dict(headSha=_HEAD), dict(headBranch='topic'), dict(conclusion='failure')])
def test_ubuntu_requires_a_timely_successful_push_of_this_commit(change):
    windows, ci = _receipts()
    with pytest.raises(ValueError, match='Ubuntu'):
        m3._platforms(_CODE, windows, ci | change)


@pytest.mark.parametrize('change', [dict(head=_HEAD), dict(m3_passed=0), dict(skipped=['test_v3_m3_archive']),
                                    dict(errors=1), dict(failed=1)])
def test_successful_workflow_cannot_replace_m3_coverage(change):
    windows, ci = _receipts()
    ci['pytest'].update(change)
    with pytest.raises(ValueError, match='Ubuntu'):
        m3._platforms(_CODE, windows, ci)


@pytest.mark.parametrize('platform', ['Windows', 'Ubuntu'])
@pytest.mark.parametrize('field', ['m3_files', 'm3_passed', 'm3_replay'])
def test_each_platform_requires_explicit_m3_coverage(platform, field):
    windows, ci = _receipts()
    proof = windows if platform == 'Windows' else ci['pytest']
    del proof[field]
    with pytest.raises(ValueError, match=platform):
        m3._platforms(_CODE, windows, ci)


@pytest.mark.parametrize('change', [dict(m3_replay=True), dict(m3_passed=True), dict(errors=False),
                                    dict(failed=False), dict(m3_files=['test_v3_m3_cli']), dict(m3_passed=1)])
def test_matching_but_incomplete_receipts_fail(change):
    windows, ci = _receipts()
    windows.update(change)
    ci['pytest'].update(change)
    with pytest.raises(ValueError):
        m3._platforms(_CODE, windows, ci)


def test_same_m3_files_with_different_pass_counts_fail():
    windows, ci = _receipts()
    windows['m3_passed'] -= 1
    with pytest.raises(ValueError, match='Windows and Ubuntu'):
        m3._platforms(_CODE, windows, ci)


@pytest.mark.parametrize('change', [dict(ok=False), dict(owned=0, closed=0), dict(owned=True, closed=True),
                                    dict(closed=5), dict(remaining_cli=1), dict(remaining_cli=False)])
def test_postflight_requires_real_ownership_and_all_sessions_closed(change):
    proof = dict(ok=True, owned=6, closed=6, remaining_cli=0)
    with pytest.raises(ValueError, match='sessions'):
        m3._sessions(proof | change)


def test_draft_covers_existing_cad_and_new_receipts_without_overwrites(tmp_path):
    archive, out = tmp_path / 'original', tmp_path / 'out'
    board = archive / 'native/t4_kitchen/t4_kitchen.eprj3'
    board.parent.mkdir(parents=True)
    board.write_bytes(b'board\r\n')
    digest = m3._write(out / 'greenfield-physics.json', {'ok': True})
    files = m3._files(archive, out)
    assert files == {'native/t4_kitchen/t4_kitchen.eprj3': sha256(b'board\r\n').hexdigest(),
                     'greenfield-physics.json': digest}
    duplicate = out / 'Native/t4_kitchen/t4_kitchen.eprj3'
    duplicate.parent.mkdir(parents=True)
    duplicate.write_bytes(b'changed')
    with pytest.raises(ValueError, match='duplicate evidence'):
        m3._files(archive, out)


def test_archive_json_limit_uses_bytes_in_existing_business_evidence(tmp_path):
    (tmp_path / 'routability-benchmark.json').write_bytes(('"' + '板' * 170_000 + '"').encode())
    with pytest.raises(ValueError, match='500 KB'):
        m3._files(tmp_path)


def test_review_binds_full_plan_path_business_hash_and_status(tmp_path):
    draft = tmp_path / m3.HANDOFF.name
    text = f'engineering_implementation (GPT -> Gemini)\n状态：`review`\n{m3.PLAN}\n{_CODE}\n'
    draft.write_bytes(text.encode())
    assert m3._review(draft, _CODE) == sha256(text.encode()).hexdigest()
    for old, new in [('review', 'accepted'), (_CODE, _HEAD), ('docs/handoffs/', '')]:
        draft.write_bytes(text.replace(old, new).encode())
        with pytest.raises(ValueError, match='043 review'):
            m3._review(draft, _CODE)


@pytest.mark.parametrize('status,relative', [('A', 'tools/extra.py'), ('A', 'docs/handoffs/supplement.md'),
                                             ('M', 'native/a.epcb2'), ('D', 'evidence/pcb.png'),
                                             ('A', 'native/new.epcb2'), ('A', 'routability-benchmark.json')])
def test_final_commit_cannot_mutate_code_or_introduce_unqualified_cad(status, relative):
    archive = m3.ARCHIVE.relative_to(m3.ROOT).as_posix()
    paths = [m3.HANDOFF.relative_to(m3.ROOT).as_posix()]
    paths.extend(f'{archive}/{name}' for name in (*m3._EVIDENCE, m3._REPORT, m3._MANIFEST))
    diff = ''.join(f'A\0{path}\0' for path in paths)
    path = relative if relative.startswith(('tools/', 'docs/')) else f'{archive}/{relative}'
    with pytest.raises(ValueError, match='archive changed|business commit'):
        m3._archive_delta(diff + f'{status}\0{path}\0')


def _package(root):
    windows, ci = _receipts()
    delivery = dict(ok=True, ci=ci, code_commit=_CODE, commits=5, handoff_sha256='e' * 64,
                    scope='published code and review draft', sessions=dict(ok=True, owned=6, closed=6, remaining_cli=0))
    r6 = 'r6-14-gates.json'
    digest = m3._write(root / r6, dict(checks=[dict(detail=windows)]))
    previous = dict(ok=True, base=m3.BASE, r6=dict(evidence=r6, sha256=digest))
    results = [previous, *[dict(ok=True) for _ in range(5)], m3._platforms(_CODE, windows, ci), delivery]
    checks = [m3._check(i, m3._write(root / name, result))
              for i, (name, result) in enumerate(zip(m3._EVIDENCE, results, strict=True), 1)]
    m3._write(root / m3._REPORT, dict(schema=m3._SCHEMA, git_commit=_CODE, ok=True, passed=8, total=8,
                                      checks=checks, scope=delivery['scope']))
    m3._write(root / m3._MANIFEST, dict(git_commit=_CODE, files=m3._files(root)))
    return delivery


def test_final_replay_binds_archived_windows_and_ubuntu_to_the_parent(tmp_path):
    business = _package(tmp_path)
    receipt = m3._published(tmp_path, _CODE, business)
    assert receipt['manifest_sha256'] == sha256((tmp_path / m3._MANIFEST).read_bytes()).hexdigest()
    assert receipt['git_commit'] == _CODE
    for change in [dict(handoff_sha256='f' * 64), dict(ci=business['ci'] | dict(databaseId=202)), dict(commits=6)]:
        with pytest.raises(ValueError, match='unbound'):
            m3._published(tmp_path, _CODE, business | change)
    with pytest.raises(ValueError, match='manifest'):
        m3._published(tmp_path, _HEAD, business)
    (tmp_path / 'parity.json').write_bytes(b'{"ok":true}\n')
    with pytest.raises(ValueError, match='manifest'):
        m3._published(tmp_path, _CODE, business)


def test_resigned_manifest_cannot_hide_substituted_gate_evidence(tmp_path):
    business = _package(tmp_path)
    report = json.loads((tmp_path / m3._REPORT).read_bytes())
    report['checks'][5] = report['checks'][4]
    m3._write(tmp_path / m3._REPORT, report)
    m3._write(tmp_path / m3._MANIFEST, dict(git_commit=_CODE, files=m3._files(tmp_path)))
    with pytest.raises(ValueError, match='misbound'):
        m3._published(tmp_path, _CODE, business)
