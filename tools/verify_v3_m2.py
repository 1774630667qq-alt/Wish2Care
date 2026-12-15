"""Phase 3B qualification. Run the Windows suite once via RG-14, bind CI to the same push."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import verify_v3_m0_m1 as phase_a
from tools.verify_release_closure import lf_sha
from tools.verify_v3_m0_m1 import REPOSITORY, TEMP, _git, _hash, _require, _run, _write
from wish2care.v3.experiments_m2 import experiments, write_decks
from wish2care.v3.extraction_controls import extraction_controls
from wish2care.v3.physical_parts import verify_elib
from wish2care.v3.physics_extractor import board_path, extract

BASE = '6400f5951976b290ccb3410e3f5ab28fd3e73a9c'
ARCHIVE = ROOT / 'artifacts/v3/041-m2-pcb-physics-and-bidirectional-cosim'
HANDOFF = ROOT / 'docs/handoffs/041-v3-m2-pcb-physics-and-bidirectional-cosim-review.md'
GATES = ('FROZEN_AND_PHASE3A_NON_REGRESSION', 'EPCB2_THREE_DOMAIN_EXTRACTION_AND_INVARIANCE',
         'COMPILED_C99_MULTIRATE_STATE_RELAY', 'EXPERIMENT_E1_R22_MISSTUFF_CEGIS',
         'EXPERIMENT_E2_BIDIRECTIONAL_POWER_FEEDBACK', 'EXPERIMENT_E3_CT_EOLR_CONCURRENCY_AND_NONBLOCKING_FIX',
         'CROSS_PLATFORM_PYTEST_AND_CI_SPEED', 'DELIVERY_MANIFEST_GIT_AND_CI_CLOSURE')
_PREFIX = 'WISH2CARE-M2-JUNIT '


def _version(executable):
    run = subprocess.run([executable, '--version'], cwd=ROOT, capture_output=True, check=True, timeout=10)
    return re.search(rb'ngspice-(\d+(?:\.\d+)?)', run.stdout + run.stderr)[1].decode()


def ci_receipt(path):
    """Called on Ubuntu after the workflow's single pytest invocation."""
    suite, = ElementTree.parse(path).iter('testsuite')
    cases = list(suite.iter('testcase'))
    physics = [c for c in cases if c.get('classname', '').split('.')[-1].startswith('test_v3_m2_')]
    files = sorted({c.attrib['classname'].split('.')[-1] for c in physics})
    skipped = [c.attrib['name'] for c in cases if c.find('skipped') is not None]
    _require(sys.platform == 'linux' and files == sorted(p.stem for p in (ROOT / 'tests').glob('test_v3_m2_*.py'))
             and physics and suite.attrib['errors'] == suite.attrib['failures'] == '0'
             and all(c.find('skipped') is None for c in physics)
             and skipped in ([], ['test_freerouting_dsn_to_ses_smoke']), 'incomplete Linux physics suite')
    version = _version('ngspice')
    _require(tuple(map(int, version.split('.'))) >= (45, 2), 'ngspice 45.2 or later required')
    print(_PREFIX + json.dumps(dict(head=_git('rev-parse', 'HEAD'), junit_sha256=_hash(path), ngspice=version,
                                    files=files, passed=len(cases)-len(skipped), skipped=skipped,
                                    m2_passed=len(physics), errors=0, failed=0), separators=(',', ':')))


def _elapsed(start, stop):
    def instant(stamp):
        return datetime.fromisoformat(stamp.replace('Z', '+00:00'))
    return (instant(stop) - instant(start)).total_seconds()


def _ubuntu(head):
    runs = json.loads(_run('gh', 'run', 'list', '--repo', REPOSITORY, '--branch', 'main', '--workflow', 'CI',
                           '--commit', head, '--event', 'push', '--limit', '1', '--json',
                           'databaseId,url,headSha,headBranch,conclusion,status,event,workflowName'))
    _require(len(runs) == 1 and runs[0]['headSha'] == head and runs[0]['headBranch'] == 'main'
             and runs[0]['event'] == 'push' and runs[0]['workflowName'] == 'CI' and runs[0]['status'] == 'completed'
             and runs[0]['conclusion'] == 'success', 'no successful main CI push for ' + head)
    run = runs[0]
    job, = json.loads(_run('gh', 'run', 'view', str(run['databaseId']), '--repo', REPOSITORY, '--json', 'jobs'))['jobs']
    seconds = _elapsed(job['startedAt'], job['completedAt'])
    _require(job['name'] == 'test' and job['conclusion'] == 'success' and 0 < seconds <= 240, 'Ubuntu CI time or result')
    logs = _run('gh', 'api', f"repos/{REPOSITORY}/actions/jobs/{job['databaseId']}/logs")
    receipt, = (json.loads(line.split(_PREFIX, 1)[1]) for line in logs.splitlines() if _PREFIX in line)
    _require(receipt['head'] == head and receipt['errors'] == receipt['failed'] == 0 and receipt['m2_passed'] > 0
             and receipt['files'] == sorted(p.stem for p in (ROOT / 'tests').glob('test_v3_m2_*.py'))
             and receipt['passed'] > 738 and re.fullmatch('[a-f0-9]{64}', receipt['junit_sha256']), 'wrong CI coverage')
    return dict(run, seconds=seconds, job=job['databaseId'], pytest=receipt)


def _phase_a(out, reuse, report):
    checks = []
    phase_a._engineering(out, checks, reuse=reuse)
    builds = json.loads((out / 'image-verification.json').read_bytes())['topologies']
    core = json.loads((out / 'core-scenarios.json').read_bytes())
    ok = (len(checks) == 8 and all(c['status'] == 'PASS' for c in checks) and len(core['scenarios']) >= 15
          and all(builds[name]['warnings'] == 0 and builds[name]['image_pairs'] == i
                  and builds[name]['counts']['checks'] == count
                  for i, (name, count) in enumerate(zip(('T1','T2','T3','T4'), (9,141,227,279)), 1)))
    return dict(ok=ok, r6_passed=report['passed'], engineering=checks, core_scenarios=len(core['scenarios']),
                images=builds, cad_receipt_sha256=_hash(phase_a.ARCHIVE / phase_a.RECEIPT)), report['checks'][-1]['detail']


def _files(root):
    return {p.relative_to(root).as_posix(): _hash(p) for p in sorted(root.rglob('*'))
            if p.is_file() and p != root / 'sha256-manifest.json'}


def _delivery(head, handoff, ci, windows):
    _require(_git('branch', '--show-current') == 'main' and _git('rev-parse', 'HEAD') == head == windows['head']
             and not _git('status', '--porcelain', '--untracked-files=all') and windows['clean']
             and _git('ls-remote', 'origin', 'refs/heads/main').split()[0] == head, 'unpublished or changed checkout')
    _git('merge-base', '--is-ancestor', BASE, head)
    commits = int(_git('rev-list', '--count', f'{BASE}..{head}'))
    draft = handoff != HANDOFF
    _require(5 <= commits <= 8 and (not draft or commits < 8), '040 commit count')
    if draft:
        _require(handoff.parent == TEMP and handoff.name == HANDOFF.name and not HANDOFF.exists()
                 and not ARCHIVE.exists(), 'unexpected draft')
        code = head
    else:
        _git('ls-files', '--error-unmatch', '--', HANDOFF.relative_to(ROOT).as_posix())
        code = _git('rev-parse', 'HEAD^')
        manifest = json.loads((ARCHIVE / 'sha256-manifest.json').read_bytes())
        files = _files(ARCHIVE)
        _require(manifest == {'git_commit': code, 'files': files}, 'archive content differs from manifest')
        published = json.loads((ARCHIVE / 'm2-closure-report.json').read_bytes())
        delivery = json.loads((ARCHIVE / 'delivery.json').read_bytes())
        _require(delivery['handoff_sha256'] == _hash(handoff) and delivery['code_commit'] == code
                 and delivery['ci']['headSha'] == code and delivery['ci']['conclusion'] == 'success'
                 and delivery['ci']['pytest']['head'] == code and delivery['ci']['seconds'] <= 240
                 and published['git_commit'] == code and published['ok'] and published['passed'] == published['total'] == 8
                 and [r['gate'] for r in published['checks']] == [f'V3M2-{i:02d}_{g}' for i,g in enumerate(GATES, 1)]
                 and all(row['status'] == 'PASS' and row['evidence'] in files for row in published['checks']),
                 'unbound code, handoff or qualification')
        _require(not _git('diff', '--name-only', code, head, '--', '.', ':(exclude)' + ARCHIVE.relative_to(ROOT).as_posix(),
                          ':(exclude)' + HANDOFF.relative_to(ROOT).as_posix()), 'archive changed code')
    text = handoff.read_text(encoding='utf-8')
    _require('engineering_implementation (GPT -> Gemini)' in text and '状态：`review`' in text and code in text,
             'invalid handoff')
    return dict(ok=True, code_commit=code, commits=commits, ci=ci, handoff=HANDOFF.relative_to(ROOT).as_posix(),
                handoff_sha256=_hash(handoff), scope='published code and review draft' if draft else 'published archive')


def _engineering(out, gate):
    boards = [extract(board_path(i)) for i in (1, 2, 3)]
    for circuit in boards:
        _write(out / (circuit.path.stem + '.json'), circuit.report())
    parts = {c.path.stem + ':' + ref: part for c in boards for ref, part in c.parts.items()}
    library = verify_elib(parts, phase_a.DEFAULT_ELIB)
    _write(out / 'elib.json', library)
    decks = {}
    controls = extraction_controls(*boards, decks=decks)
    controls['ok'] &= library['ok'] and library['checked'] == len(parts) == 138
    gate('extraction.json', controls)
    run = experiments(*boards[:2], 'all', None, decks)
    write_decks(out / 'decks', decks)
    result, host = run['experiments'], run['host']
    relay = result['E2']['relay']
    gate('state-relay.json', dict(ok=relay['ok'] and host['ct_samples'] == 16 and host['ct_step_us'] == 1250
                                  and all(host['sources_sha256_lf'][f'firmware/v3_core/{name}'] == lf_sha(
                                      ROOT / 'firmware/v3_core' / name) for name in ('care_v3.c', 'care_v3.h', 'cosim_bridge.c')),
                                  host=host, relay=relay))
    for label in ('E1', 'E2', 'E3'):
        gate(label + '.json', result[label])


def verify(out, *, reuse=None, handoff=HANDOFF, engineering=False):
    phase_a._environment()
    head = _git('rev-parse', 'HEAD')
    frozen = phase_a.ARCHIVE.relative_to(ROOT).as_posix()
    _require(not _git('diff', '--name-only', BASE, '--', frozen)
             and not _git('status', '--porcelain', '--untracked-files=all', '--', frozen), '039 was modified')
    _require(not (Path.home() / '.platformio').exists(), 'unapproved user profile cache')
    _require(out.is_relative_to(TEMP) and out != TEMP and not out.exists(), 'use a new D: tmp result directory')
    out.mkdir()
    checks = []

    def gate(filename, result):
        _write(out / filename, result)
        i = len(checks) + 1
        label = f'V3M2-{i:02d}_{GATES[i-1]}'
        ok = result['ok'] is True
        checks.append(dict(gate=label, status='PASS' if ok else 'FAIL', evidence=filename))
        print(checks[-1]['status'], label, flush=True)
        _require(ok, f'{label}: see {filename}')

    previous, windows = _phase_a(out, reuse, phase_a._baseline(out))
    gate('regression.json', previous)
    _engineering(out, gate)
    if engineering:
        print('Engineering checks complete. Publication gates require the corresponding main push.')
        return
    ci = _ubuntu(head)
    local_version = json.loads((out / 'ngspice-q1.json').read_bytes())['continuous']['simulator'].removeprefix('ngspice-')
    passed = (windows['ok'] and windows['head'] == head and windows['passed'] > 739 and windows['clean']
              and windows['tracked_files'] == windows['files_scanned'] and not any(windows[k] for k in
              ('failed','errors','skipped','files_matching_privacy_pattern','files_matching_key_pattern'))
              and int(local_version.split('.')[0]) >= 47)
    gate('platforms.json', dict(ok=passed, windows=windows, ngspice=local_version, ubuntu=ci))
    delivery = _delivery(head, handoff, ci, windows)
    gate('delivery.json', delivery)
    _write(out / 'm2-closure-report.json', dict(schema='wish2care.m2-closure/v3', git_commit=head, ok=True,
           passed=len(checks), total=len(GATES), checks=checks, utc=datetime.now(timezone.utc).isoformat()))
    _require(all(p.stat().st_size <= 500_000 for p in out.rglob('*.json')), 'oversized report')
    _write(out / 'sha256-manifest.json', dict(git_commit=head, files=_files(out)))
    print(f'{len(checks)}/{len(GATES)} PASS at {head}', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ci-receipt', type=Path, help='Ubuntu CI: summarize the current JUnit XML')
    parser.add_argument('--output-dir', type=Path, help='New result directory under D:/Wish2Care_Toolchains/tmp')
    parser.add_argument('--verify-builds-from', type=Path, help='Revalidate retained M1 compiler output and image pairs')
    parser.add_argument('--review-draft', type=Path, help='Package the pending 041 before the archive commit')
    parser.add_argument('--engineering', action='store_true', help='Run physical and regression checks without publication')
    args = parser.parse_args()
    if args.ci_receipt:
        ci_receipt(args.ci_receipt)
    else:
        output = args.output_dir or TEMP / ('v3-m2-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
        print('Evidence:', output, flush=True)
        verify(output.resolve(), reuse=args.verify_builds_from.resolve() if args.verify_builds_from else None,
               handoff=args.review_draft.resolve() if args.review_draft else HANDOFF, engineering=args.engineering)
