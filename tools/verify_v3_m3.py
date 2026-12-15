"""Qualify Phase 3C and bind the native designs, review and two main push receipts."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.eda_boundary.m3_regression import BASE, regression
from tools.verify_v3_m0_m1 import TEMP, _git, _hash, _require, _write

ARCHIVE = ROOT / 'artifacts/v3/043-m3-native-macro-cad'
HANDOFF = ROOT / 'docs/handoffs/043-v3-m3-native-macro-cad-and-greenfield-synthesis-review.md'
PLAN = 'docs/handoffs/042-gemini-v3-m3-native-first-macro-cad-and-greenfield-synthesis-plan.md'
GATES = ('FROZEN_AND_PHASE3AB_NON_REGRESSION', 'TEN_STEP_NATIVE_SCHEMATIC_ZERO_DRC',
         'FOUR_LAYER_PARITY_AND_MACRO_CHANNEL_PRESCREEN', 'DYNAMIC_0P1MIL_FREEROUTING_AND_20_VARIANT_BENCHMARK',
         'TRUE_6MIL_POURS_ZERO_FLOATING_GND_AND_STRICT_PCB_DRC', 'GREENFIELD_M2_PHYSICS_AND_POLARITY_HEALING',
         'CROSS_PLATFORM_PYTEST_AND_CI_SPEED', 'DELIVERY_MANIFEST_SESSION_HYGIENE_AND_CI_CLOSURE')
_NATIVE = ('schematics', 'parity', 'routing', 'boards', 'physics')
_EVIDENCE = ('regression.json', 'schematics.json', 'parity.json', 'routing.json', 'boards.json',
             'greenfield-physics.json', 'platforms.json', 'delivery.json')
_REPORT = 'm3-closure-report.json'
_SCHEMA = 'wish2care.m3-closure/v3'
_MANIFEST = 'sha256-manifest.json'


def _json_bytes(path):
    _require(path.stat().st_size <= 500_000, f'{path.name} exceeds 500 KB')
    return path.read_bytes()


def _read(path):
    return json.loads(_json_bytes(path).decode('utf-8'))


def _files(*roots):
    """The code tree and pending qualification must be disjoint, even on Windows."""
    files = {}
    seen = set()
    for root in roots:
        for path in sorted(root.rglob('*')):
            _require(not path.is_symlink(), f'linked evidence: {path}')
            if not path.is_file() or path == root / _MANIFEST:
                continue
            name = path.relative_to(root).as_posix()
            _require(name.casefold() not in seen, f'duplicate evidence: {name}')
            seen.add(name.casefold())
            if path.suffix.lower() == '.json':
                data = _json_bytes(path)
                json.loads(data.decode('utf-8'))
                files[name] = sha256(data).hexdigest()
            else:
                files[name] = _hash(path)
    return files


def _check(number, digest, ok=True):
    return dict(gate=f'V3M3-{number:02d}_{GATES[number-1]}', status='PASS' if ok else 'FAIL',
                evidence=_EVIDENCE[number-1], sha256=digest)


def _sessions(proof):
    _require(proof['ok'] is True and all(type(proof[key]) is int for key in ('remaining_cli', 'owned', 'closed'))
             and proof['remaining_cli'] == 0 and proof['owned'] == proof['closed'] > 0,
             'unclosed or unaccounted Wish2Care sessions')


def _platforms(head, windows, ci):
    from tools.eda_boundary.m3_ci import valid_coverage
    from tools.eda_boundary.repository_check import m3_files

    files = m3_files(ROOT)
    receipt = ci['pytest']
    _require(ci['headSha'] == receipt['head'] == head and ci['event'] == 'push' and ci['headBranch'] == 'main'
             and ci['workflowName'] == 'CI' and ci['status'] == 'completed' and ci['conclusion'] == 'success'
             and type(ci.get('seconds')) in (int, float) and 0 < ci['seconds'] <= 240
             and receipt.get('skipped') in ([], ['test_freerouting_dsn_to_ses_smoke'])
             and valid_coverage(receipt, files), 'Ubuntu main push, M3 suite or CI time')
    _require(windows['ok'] is True and windows['clean'] is True and windows['head'] == head
             and valid_coverage(windows, files) and windows['passed'] > 795
             and all(type(windows.get(k)) is int for k in ('tracked_files', 'files_scanned'))
             and windows['tracked_files'] == windows['files_scanned'] > 0
             and all(type(windows.get(k)) is int and windows[k] == 0 for k in
                     ('git_exit', 'returncode', 'skipped', 'files_matching_privacy_pattern', 'files_matching_key_pattern')),
             'Windows pytest, checkout or privacy scan')
    _require(windows['m3_passed'] == receipt['m3_passed'], 'Windows and Ubuntu M3 pass counts differ')
    return dict(ok=True, windows=windows, ubuntu=ci)


def _review(handoff, code):
    text = handoff.read_text(encoding='utf-8')
    _require('engineering_implementation (GPT -> Gemini)' in text and '状态：`review`' in text
             and PLAN in text and code in text, '043 review, 042 plan or business commit missing')
    return _hash(handoff)


def _archive_delta(diff):
    # Git --name-status -z --no-renames emits alternating status and path fields.
    prefix = ARCHIVE.relative_to(ROOT).as_posix() + '/'
    review = HANDOFF.relative_to(ROOT).as_posix()
    fields = iter(diff.removesuffix('\0').split('\0'))
    added = set()
    for status, path in zip(fields, fields, strict=True):
        _require(status == 'A' and (path == review or path.startswith(prefix)), f'archive changed {path}')
        added.add(path)
    _require(review in added and all(prefix + name in added for name in (*_EVIDENCE, _REPORT, _MANIFEST)),
             '043 receipt must be added in one archive commit')
    _require(not any(path.startswith((prefix + 'native/', prefix + 'evidence/'))
                     or path == prefix + 'routability-benchmark.json' for path in added),
             'native qualification inputs must already be in the business commit')


def _published(root, code, delivery):
    files = _files(root)
    _require(_read(root / _MANIFEST) == dict(git_commit=code, files=files), 'archive differs from manifest')
    report = _read(root / _REPORT)
    checks = [_check(i, files[name]) for i, name in enumerate(_EVIDENCE, 1)]
    _require(report['schema'] == _SCHEMA and report['git_commit'] == code and report['ok'] is True
             and report['scope'] == delivery['scope'] and report['passed'] == report['total'] == len(GATES)
             and report['checks'] == checks, 'incomplete or misbound M3 qualification')
    for name in _EVIDENCE[1:6]:
        _require(_read(root / name)['ok'] is True, f'failed archived gate: {name}')
    regression_report = _read(root / _EVIDENCE[0])
    r6 = regression_report['r6']
    _require(regression_report['ok'] is True and regression_report['base'] == BASE and r6['evidence'] == 'r6-14-gates.json'
             and r6['sha256'] == files[r6['evidence']], 'archived regression source')
    windows = _read(root / r6['evidence'])['checks'][-1]['detail']
    _require(_read(root / 'platforms.json') == _platforms(code, windows, delivery['ci'])
             and _read(root / 'delivery.json') == delivery, 'unbound code CI, handoff or session receipt')
    return dict(git_commit=code, manifest_sha256=_hash(root / _MANIFEST), files=len(files))


def _delivery(head, handoff, ci, sessions):
    from tools.eda_boundary.m3_ci import ubuntu

    _require(_git('branch', '--show-current') == 'main' and _git('rev-parse', 'HEAD') == head
             and not _git('status', '--porcelain', '--untracked-files=all')
             and _git('ls-remote', 'origin', 'refs/heads/main').split() == [head, 'refs/heads/main'],
             'unpublished or changed checkout')
    _require(not (Path.home() / '.platformio').exists(), 'unapproved user profile cache')
    draft = handoff != HANDOFF
    commits = int(_git('rev-list', '--count', f'{BASE}..{head}'))
    _require(5 <= commits + int(draft) <= 8, '042 commit count including one archive commit')
    names = _git('ls-tree', '-r', '-z', '--name-only', head, '--', ARCHIVE.relative_to(ROOT).as_posix())
    tracked = {ROOT / path for path in names.split('\0') if path}
    _require(tracked == {path for path in ARCHIVE.rglob('*') if path.is_file()}, 'untracked or missing evidence')
    if draft:
        _require(handoff == TEMP / HANDOFF.name and not HANDOFF.exists() and not (ARCHIVE / _MANIFEST).exists(),
                 'unexpected review draft or prior archive')
        code = head
    else:
        _, code = _git('rev-list', '--parents', '-n', '1', head).split()
        _archive_delta(_git('diff', '--name-status', '-z', '--no-renames', code, head))
    digest = _review(handoff, code)
    business = dict(ok=True, code_commit=code, commits=commits if draft else commits - 1,
                    ci=ci if draft else ubuntu(code), sessions=sessions, handoff=HANDOFF.relative_to(ROOT).as_posix(),
                    handoff_sha256=digest, scope='published code and review draft')
    if draft:
        return business
    archive = _published(ARCHIVE, code, business)
    _require(ci['databaseId'] != business['ci']['databaseId'], 'archive requires a separate CI push')
    return dict(business, commits=commits, ci=ci, code_ci=business['ci'], archive=archive, scope='published archive')


def verify(out, *, reuse=None, handoff=HANDOFF, engineering=False):
    from eda_adapter.v3.archive import verify_archive

    out = out.resolve()
    _require(TEMP in out.parents and not out.exists(), 'use a new D: tmp result directory')
    out.mkdir()
    head = _git('rev-parse', 'HEAD')
    checks = []

    def gate(result):
        name = _EVIDENCE[len(checks)]
        check = _check(len(checks) + 1, _write(out / name, result), result['ok'] is True)
        checks.append(check)
        print(check['status'], check['gate'], flush=True)
        _require(result['ok'] is True, f"{check['gate']}: see {name}")

    previous, windows = regression(out, reuse)
    gate(previous)
    native = verify_archive(ARCHIVE)
    for key in _NATIVE:
        gate(native[key])
    _require(native['ok'] is True, 'native archive failed verification')
    _sessions(native['sessions'])
    if engineering:
        print('Engineering checks complete. Publication gates require the corresponding main push.')
        return
    from tools.eda_boundary.m3_ci import ubuntu

    ci = ubuntu(head)
    gate(_platforms(head, windows, ci))
    delivery = _delivery(head, handoff, ci, native['sessions'])
    gate(delivery)
    _write(out / _REPORT, dict(schema=_SCHEMA, git_commit=head, ok=True, passed=len(checks), total=len(GATES),
                               checks=checks, utc=datetime.now(timezone.utc).isoformat(), scope=delivery['scope']))
    # A draft covers the union that will be committed. A final rerun is independent
    # of the immutable, parent-bound manifest already checked by _published.
    roots = (ARCHIVE, out) if handoff != HANDOFF else (out,)
    _write(out / _MANIFEST, dict(git_commit=head, files=_files(*roots)))
    print(f"{len(checks)}/{len(GATES)} PASS at {head} ({delivery['scope']})", flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, help='New result directory under D:/Wish2Care_Toolchains/tmp')
    parser.add_argument('--verify-builds-from', type=Path, help='Revalidate retained M1 compiler output and images')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--review-draft', type=Path, help='Qualify the pending 043 before the archive commit')
    mode.add_argument('--engineering', action='store_true', help='Run engineering checks without publication')
    args = parser.parse_args()
    if args.review_draft and args.review_draft.resolve() != TEMP / HANDOFF.name:
        parser.error(f'--review-draft must be {TEMP / HANDOFF.name}')
    output = args.output_dir or TEMP / ('v3-m3-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
    print('Evidence:', output, flush=True)
    verify(output, reuse=args.verify_builds_from.resolve() if args.verify_builds_from else None,
           handoff=args.review_draft.resolve() if args.review_draft else HANDOFF, engineering=args.engineering)
