"""Qualify Phase 3A in the real checkout and bind the release to its main push."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.eda_boundary.v3_cad_qualification import RECEIPT, verify_cad
from tools.eda_boundary.v3_elib import DEFAULT_ELIB
from wish2care.v3.benchmarks import BENCHMARK_TEXTS
from wish2care.v3.build_evidence import verify_builds
from wish2care.v3.contracts import acoustic_qualification
from wish2care.v3.core_build import core_qualification
from wish2care.v3.firmware_gen_v3 import firmware_qualification, generate_family_firmware
from wish2care.v3.modules import module_qualification
from wish2care.v3.mutations import mutation_qualification
from wish2care.v3.ngspice_relay import relay_qualification
from wish2care.v3.qualification import verify_quotes, verify_synthesis
from wish2care.v3.synthesizer import synthesize_qualification

TOOLCHAIN = Path('D:/Wish2Care_Toolchains')
TEMP = TOOLCHAIN / 'tmp'
ARCHIVE = ROOT / 'artifacts/v3/039-m0-m1-foundation-and-synthesis'
BASE = '02f90bfea88fca368384bd9f3ec3d1bba9a8d5ed'
R6 = 'e68242d02fea5e89d5e3fc62b530c1b9f219af10'
REPOSITORY = '1774630667qq-alt/Wish2Care'
HANDOFF = ROOT / 'docs/handoffs/039-v3-m0-m1-foundation-and-multiboard-synthesis-review.md'
FROZEN = ('designs/care_node_mini', 'designs/staging/care_node_mini_e2e', 'firmware/care_node_mini',
          'designs/staging/care_mesh_pro_v2', 'firmware/care_mesh_pro', 'tools/verify_release_closure.py',
          'artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics')
GATES = ('FROZEN_BASELINES_INTACT', 'ACOUSTIC_AND_TIMER_CONTRACT', 'NATIVE_MUTATION_SBH_011',
         'OCCUPANCY_AND_SHARED_C99_CORE', 'NGSPICE_RELAY_QUALIFICATION', 'NATIVE_CAD_GREENFIELD_QUALIFICATION',
         'UNIFIED_Z3_MULTIBOARD_SYNTHESIS', 'THREE_TIER_QUOTE_INTEGRITY', 'MULTI_TOPOLOGY_ESP32_AND_HOST_BUILDS',
         'PYTEST_SPEED_GIT_AND_CI_CLOSURE')


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _hash(path):
    return sha256(path.read_bytes()).hexdigest()


def _write(path, value):
    data = (json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + '\n').encode()
    _require(len(data) <= 500_000, f'{path.name} exceeds 500 KB')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return sha256(data).hexdigest()


def _run(*cmd):
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=90, check=True).stdout.decode().strip()


def _git(*args):
    return _run('git', '--no-optional-locks', *args)


def _environment():
    _require(os.name == 'nt' and TOOLCHAIN.resolve() == TOOLCHAIN and TEMP.resolve() == TEMP, 'D: toolchain required')
    os.environ.update(TMP=str(TEMP), TEMP=str(TEMP), TMPDIR=str(TEMP), WISH2CARE_TOOLCHAIN_ROOT=str(TOOLCHAIN),
                      PYTHONPATH=str(ROOT), PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1', WISH2CARE_ENABLE_NETWORK_MODE='0',
                      PLATFORMIO_CORE_DIR=str(TOOLCHAIN / 'platformio'), PIP_CACHE_DIR=str(TOOLCHAIN / 'pip-cache'))
    os.environ.pop('NODE_OPTIONS', None)
    os.environ.pop('CI', None)
    _require(Path(_git('rev-parse', '--show-toplevel')).resolve() == ROOT, 'run in the real checkout')
    _require(not _git('diff', '--name-only', R6, '--', *FROZEN)
             and not _git('status', '--porcelain', '--untracked-files=all', '--', *FROZEN)
             and not (ROOT / 'designs/care_mesh_pro').exists(), 'frozen or unapproved paths changed')


def _baseline(out):
    with tempfile.TemporaryDirectory(dir=TEMP, prefix='v3-r6-') as folder:
        work = Path(folder)
        env = dict(os.environ, PLATFORMIO_WORKSPACE_DIR=str(work / 'workspace'),
                   PLATFORMIO_BUILD_DIR=str(work / 'build'), PLATFORMIO_LIBDEPS_DIR=str(work / 'libdeps'))
        command = [sys.executable, '-B', 'tools/verify_release_closure.py', '--build-dir', TEMP / 'R6/_tmp/main-build',
                   '--output-dir', work / 'release']
        proc = subprocess.run(command, cwd=ROOT, env=env, timeout=1800)
        report = json.loads((work / 'release/release-closure-14-gates.json').read_bytes())
    _write(out / 'r6-14-gates.json', report)
    checks = report['checks']
    _require(proc.returncode == 0 and report['ok'] and report['passed'] == report['total'] == len(checks) == 14
             and all(c['ok'] for c in checks) and checks[1]['detail']['last_registry_active'] == 0
             and checks[0]['detail']['actual_profile_cache_exists'] is False, 'R6 gate failure')
    return report


def _delivery(head, pytest, handoff):
    _require(_git('branch', '--show-current') == 'main' and head == _git('rev-parse', 'HEAD') == pytest['head']
             and pytest['clean'] and not _git('status', '--porcelain', '--untracked-files=all'), 'checkout changed')
    _require(_git('ls-remote', 'origin', 'refs/heads/main').split()[0] == head, 'unpublished checkout')
    _git('merge-base', '--is-ancestor', BASE, head)
    commits = int(_git('rev-list', '--count', f'{BASE}..{head}'))
    _require(5 <= commits <= 8, 'commit count')
    _require(pytest['passed'] > 627 and pytest['files_scanned'] == pytest['tracked_files']
             and all(pytest[k] == 0 for k in ('failed', 'errors', 'skipped', 'files_matching_privacy_pattern',
                                               'files_matching_key_pattern')), 'pytest or scan')
    speed = json.loads((ARCHIVE / 'pytest-reuse.json').read_bytes())
    _require(speed['ok'] and 0 < speed['after_seconds'] < speed['before_seconds']
             and speed['checks']['before'] == speed['checks']['after'] == speed['workload_calls']
             and all(speed['cache_stats'][name]['hits'] > 0 and speed['cache_stats'][name]['misses'] == 1
                     for name in ('run_theater', 'build_workbench', 'verify_circuits')), 'reuse benchmark')
    runs = json.loads(_run('gh', 'run', 'list', '--repo', REPOSITORY, '--branch', 'main', '--workflow', 'CI',
                           '--commit', head, '--event', 'push', '--limit', '1', '--json',
                           'databaseId,url,headSha,headBranch,conclusion,status,event,workflowName'))
    _require(len(runs) == 1 and runs[0]['headSha'] == head and runs[0]['headBranch'] == 'main'
             and runs[0]['workflowName'] == 'CI' and runs[0]['event'] == 'push'
             and runs[0]['status'] == 'completed' and runs[0]['conclusion'] == 'success', 'no passing push CI for HEAD')
    # A release receipt cannot contain the hash of the commit that adds it.
    # Bind the review bytes to the clean, published code commit before packaging.
    draft = handoff != HANDOFF
    if draft:
        _require(handoff.parent == TEMP and handoff.name == HANDOFF.name and not HANDOFF.exists() and commits < 8,
                 'unexpected handoff draft or no room for archive commit')
        code = head
    else:
        _git('ls-files', '--error-unmatch', '--', HANDOFF.relative_to(ROOT).as_posix())
        receipt = json.loads((ARCHIVE / 'delivery.json').read_bytes())
        code = receipt['pytest']['head']
        _require(receipt['handoff_sha256'] == _hash(HANDOFF) and _git('rev-parse', f'{head}^') == code,
                 'review bytes or archived code commit changed')
        manifest = json.loads((ARCHIVE / 'sha256-manifest.json').read_bytes())
        files = {p.relative_to(ARCHIVE).as_posix(): _hash(p) for p in ARCHIVE.rglob('*')
                 if p.is_file() and p != ARCHIVE / 'sha256-manifest.json'}
        _require(manifest == {'git_commit': code, 'files': files}, 'incomplete or changed archive')
        published = json.loads((ARCHIVE / 'm0-m1-closure-report.json').read_bytes())
        _require(published['git_commit'] == receipt['ci']['headSha'] == code and receipt['ci']['conclusion'] == 'success'
                 and published['ok'] and published['passed'] == published['total'] == len(GATES)
                 and [row['gate'] for row in published['checks']] == [f'V3G-{i:02d}_{g}' for i, g in enumerate(GATES, 1)]
                 and all(row['status'] == 'PASS' and row['evidence'] in files for row in published['checks']),
                 'incomplete engineering qualification')
    text = handoff.read_text(encoding='utf-8')
    _require('engineering_implementation (GPT -> Gemini)' in text and '状态：`review`' in text and code in text,
             '039 review missing or wrong code reference')
    return {'ok': True, 'pytest': pytest, 'reuse': speed, 'commits': commits, 'ci': runs[0],
            'handoff': HANDOFF.relative_to(ROOT).as_posix(), 'handoff_sha256': _hash(handoff),
            'qualification_scope': 'published code and review draft' if draft else 'published archive'}


def _gate(checks, number, result, evidence):
    name = f'V3G-{number:02d}_{GATES[number-1]}'
    ok = result.get('ok') is True
    checks.append({'gate': name, 'status': 'PASS' if ok else 'FAIL', 'evidence': evidence})
    print(checks[-1]['status'], name, flush=True)
    _require(ok, (name, result.get('stage'), result.get('error') or result.get('reason') or evidence))


def _engineering(out, checks, *, reuse=None):
    for number, filename, measure in (
        (2, 'acoustic-ledc.json', acoustic_qualification), (3, 'native-mutation.json', mutation_qualification),
        (4, 'core-scenarios.json', core_qualification), (5, 'ngspice-q1.json', relay_qualification),
    ):
        result = measure()
        _write(out / filename, result)
        _gate(checks, number, result, filename)
    _gate(checks, 6, verify_cad(ARCHIVE), RECEIPT)
    modules = module_qualification(db=DEFAULT_ELIB)
    _write(out / 'typed-modules.json', modules)
    _require(modules['ok'], 'module contracts failed')
    synthesis = synthesize_qualification()
    _require(synthesis['ok'], 'public wishes or diagnostics failed')
    families = synthesis['families']
    for label, family in families.items():
        _write(out / f'{label}.json', {'text': BENCHMARK_TEXTS[label], 'ir': family})
    generated = out / 'generated'
    name = 'v3-firmware-builds.json'
    if reuse is None:
        print('Building generated GCC and ESP32 targets', flush=True)
        builds = firmware_qualification(families, output_dir=generated)
    else:
        # Recheck every source, host output, log, binary and build ID against the
        # live solution. Never fall back to a cached PASS when a file is absent.
        builds = json.loads((reuse / name).read_bytes())
        _require(builds['topologies'].keys() == families.keys(), 'missing or extra build targets')
        for label, family in families.items():
            entry = builds['topologies'][label]
            fresh = generate_family_firmware(family, generated / label)
            _require(all(entry[k] == value for k, value in fresh.items()), f'{label}: stale sources or build IDs')
            entry['source_dir'] = str(generated / label)
    _write(out / name, builds)
    for number, filename, measure in (
        (7, 'synthesis.json', lambda: verify_synthesis(synthesis, generated)),
        (8, 'quote-integrity.json', lambda: verify_quotes(families)),
        (9, 'image-verification.json', lambda: verify_builds(builds, families)),
    ):
        result = measure()
        _write(out / filename, result)
        _gate(checks, number, result, filename)


def verify(out, *, engineering=False, reuse=None, handoff=HANDOFF):
    _environment()
    head = _git('rev-parse', 'HEAD')
    _require(out.is_relative_to(TEMP) and out != TEMP and not out.exists(), 'use a new D: tmp result directory')
    out.mkdir()
    checks = []
    if not engineering:
        baseline = _baseline(out)
        _gate(checks, 1, baseline, 'r6-14-gates.json')
    _engineering(out, checks, reuse=reuse)
    if engineering:
        print('Engineering checks complete. Release, Git and CI checks require a clean, published checkout.')
        return
    delivery = _delivery(head, baseline['checks'][-1]['detail'], handoff)
    _write(out / 'delivery.json', delivery)
    _gate(checks, 10, delivery, 'delivery.json')
    for file in [ARCHIVE / RECEIPT, ARCHIVE / 'pytest-reuse.json', *ARCHIVE.glob('cad-*.png')]:
        shutil.copyfile(file, out / file.name)
    shutil.copytree(ARCHIVE / 'native', out / 'native')
    _require(len(checks) == 10 and all(c['status'] == 'PASS' for c in checks), 'incomplete gate set')
    result = {'schema': 'wish2care.m0-m1-closure/v3', 'git_commit': head, 'ok': True, 'passed': len(checks),
              'total': len(GATES), 'checks': checks, 'utc': datetime.now(timezone.utc).isoformat()}
    _write(out / 'm0-m1-closure-report.json', result)
    files = {p.relative_to(out).as_posix(): _hash(p) for p in sorted(out.rglob('*')) if p.is_file()}
    _require(all(p.stat().st_size <= 500_000 for p in out.rglob('*.json')), 'oversized report')
    _write(out / 'sha256-manifest.json', {'git_commit': head, 'files': files})
    print(f"{result['passed']}/{result['total']} PASS at {head}", flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, help='New directory directly under D:/Wish2Care_Toolchains/tmp')
    parser.add_argument('--engineering', action='store_true', help='Run M0 and M1 checks 02–09 only, without release status')
    parser.add_argument('--verify-builds-from', type=Path, help='Recheck retained builds instead of compiling again')
    parser.add_argument('--review-draft', type=Path, help='Packaging only: hash the pending 039 in D: tmp before its archive commit')
    args = parser.parse_args()
    output = args.output_dir or TEMP / ('v3-check-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
    print('Evidence:', output, flush=True)
    verify(output.resolve(), engineering=args.engineering, handoff=args.review_draft.resolve() if args.review_draft else HANDOFF,
           reuse=args.verify_builds_from.resolve() if args.verify_builds_from else None)
