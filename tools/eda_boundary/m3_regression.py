"""V3M3-01. Replay the frozen R6 suite once, then qualify Phase 3A and 3B engineering."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from tools import verify_v3_m0_m1 as phase_a, verify_v3_m2 as phase_b
from tools.eda_boundary.release_assets import sha
from tools.eda_boundary.v3_cad_qualification import AUDITED_CLI_SHA, EDITOR, registry_evidence
from tools.verify_v3_m0_m1 import ROOT, TEMP, _git, _require, _write

BASE = 'da8d271cea0c61fcdcdacfb14538376f7ea772e3'
_R6 = 'r6-14-gates.json'
_EXTENDED = {'C80270', 'C64520', 'C161860', 'C161861', 'C146128', 'C82227', 'C485517', 'C255316'}


def _archive(root: Path) -> dict:
    data = (root / 'sha256-manifest.json').read_bytes()
    manifest = json.loads(data)
    files = manifest['files']
    _require(files and files == phase_b._files(root), f'{root.name}: archive differs from manifest')
    return dict(path=root.relative_to(ROOT).as_posix(), git_commit=manifest['git_commit'],
                files=len(files), manifest_sha256=sha256(data).hexdigest())


def _frozen() -> dict:
    paths = (*phase_a.FROZEN, 'artifacts/v3/039-*', 'artifacts/v3/041-*')
    _git('merge-base', '--is-ancestor', BASE, 'HEAD')
    _require(not _git('diff', '--name-only', BASE, '--', *paths)
             and not _git('status', '--porcelain', '--untracked-files=all', '--', *paths),
             '042 frozen baseline changed')
    return {'039': _archive(phase_a.ARCHIVE), '041': _archive(phase_b.ARCHIVE)}


def _registry_proof(stdout: bytes, returncode: int) -> dict:
    """Hash the exact bytes RG-02 hashes, retaining only redacted path evidence."""
    envelope = json.loads(stdout)
    _require(returncode == 0 and isinstance(envelope, dict) and envelope.get('ok') is True
             and isinstance(envelope.get('value'), list), 'registry probe failed')
    rows = envelope['value']
    _require(all(isinstance(row, dict) and row.get('origin') and row.get('status') for row in rows),
             'incomplete registry')
    return dict(registry_evidence(rows), stdout_sha256=sha256(stdout).hexdigest())


def _sample_registry(env: dict) -> dict:
    _require(sha(EDITOR) == AUDITED_CLI_SHA, 'unexpected editor build')
    result = subprocess.run([EDITOR, 'session', 'list', '--json'], cwd=ROOT, env=env,
                            capture_output=True, timeout=60)
    return _registry_proof(result.stdout, result.returncode)


def _run_frozen():
    """Run R6's unchanged command and observe its one session-list response.

    Independent invocations include a variable durationMs. Observe boundary's
    return in the child, without replacing any command, function or result.
    Only the redacted receipt leaves this process.
    """
    from tools import verify_release_closure as frozen

    samples = []

    def observe(frame, event, value):
        if event == 'return' and frame.f_code is frozen.boundary.__code__:
            sys.setprofile(None)
            result = frame.f_locals.get('result')
            if result is not None:
                samples.append(_registry_proof(result.stdout, result.returncode))

    sys.setprofile(observe)
    try:
        code = frozen.main()
    finally:
        sys.setprofile(None)
    sample, = samples
    _write(Path(sys.argv[sys.argv.index('--output-dir') + 1]) / 'registry.json', sample)
    return code


def _r6_receipt(report: dict, returncode: int, measured: dict, after: dict) -> dict:
    """Keep the frozen verdict verbatim, including the global active count in RG-02."""
    checks = report['checks']
    _require(report['schema'] == 'wish2care.release-closure/v2' and report['total'] == len(checks) == 14
             and all(row['gate'].startswith(f'RG-{i:02d}_') for i, row in enumerate(checks, 1))
             and checks[1]['gate'] == 'RG-02_BOUNDARY_SAFETY'
             and checks[-1]['gate'] == 'RG-14_PYTEST_528_REAL_GIT_AND_SECRETS', 'incomplete R6 report')
    for i, row in enumerate(checks, 1):
        if i != 2:
            _require(row['ok'] is True and row['detail']['ok'] is True, f"R6 failure: {row['gate']}")
    _require(checks[0]['detail']['actual_profile_cache_exists'] is False, 'unapproved profile cache')

    row = checks[1]
    detail = row['detail']
    active = detail.get('last_registry_active')
    _require(type(active) is int and active >= 0 and detail['git_exit'] == detail['protected_git_changes'] == 0
             and detail['formal_exists'] is False and detail['fresh_registry'] is True
             and detail['registry_source'] == 'session list --json' and detail['exit'] == 0
             and re.fullmatch('[a-f0-9]{64}', detail['stdout_sha256']) and detail['last_registry_utc']
             and detail['postflight_utc'], 'RG-02 boundary or registry failure')
    clean = active == 0
    _require(row['ok'] is clean and detail['ok'] is clean and report['ok'] is clean
             and report['passed'] == (14 if clean else 13) and returncode == (0 if clean else 1),
             'inconsistent R6 gate results')
    for name, proof in (('RG-02', measured), ('after', after)):
        paths = proof['external_paths_sha256']
        _require(proof['remaining_cli'] == proof['unidentified'] == 0 and len(paths) == proof['active_cli']
                 and all(re.fullmatch('[a-f0-9]{64}', digest) for digest in paths),
                 f'{name}: local, unidentified or unaccounted CLI session')
    _require(measured['stdout_sha256'] == detail['stdout_sha256'], 'RG-02 has no matching external-only proof')
    _require(measured['active_cli'] == active, 'RG-02 registry count mismatch')
    return dict(ok=True, raw_ok=report['ok'], passed=report['passed'], total=report['total'], returncode=returncode,
                external_only_exception=not clean, rg02=row, registry=measured, after=after, evidence=_R6)


def _baseline(out: Path) -> tuple[dict, dict]:
    # The old Phase 3A wrapper rejects any nonzero exit before exposing its value.
    # Run the same frozen executable once so exit 1 can be audited under 042 §2.2.
    with TemporaryDirectory(dir=TEMP, prefix='v3-r6-') as folder:
        work = Path(folder)
        env = dict(os.environ, PLATFORMIO_WORKSPACE_DIR=str(work / 'workspace'),
                   PLATFORMIO_BUILD_DIR=str(work / 'build'), PLATFORMIO_LIBDEPS_DIR=str(work / 'libdeps'))
        command = [sys.executable, '-B', '-m', 'tools.eda_boundary.m3_regression', '--build-dir',
                   TEMP / 'R6/_tmp/main-build', '--output-dir', work / 'release']
        proc = subprocess.run(command, cwd=ROOT, env=env, timeout=1800)
        measured = json.loads((work / 'release/registry.json').read_bytes())
        report = json.loads((work / 'release/release-closure-14-gates.json').read_bytes())
        digest = _write(out / _R6, report)
        after = _sample_registry(env)
    receipt = _r6_receipt(report, proc.returncode, measured, after)
    receipt['sha256'] = digest
    return report, receipt


def _modules(out: Path) -> dict:
    library = json.loads((out / 'typed-modules.json').read_bytes())['library']
    _require(library['live_lookup'] and not library['mismatched'] and _EXTENDED <= library['classes'].keys(),
             'incomplete M3 elib coverage')
    # verify_cad checks part records. The SQLite file digest is provenance only.
    digest = sha256()
    with phase_a.DEFAULT_ELIB.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return dict(evidence='typed-modules.json', sku_count=library['sku_count'], extended=sorted(_EXTENDED),
                library_sha256=digest.hexdigest())


def regression(out: Path, reuse: Path | None) -> tuple[dict, dict]:
    """Write evidence under the M3 output root and return the summary and RG-14 Windows result."""
    phase_a._environment()
    _require(out.resolve() == out and TEMP in out.parents and not (out / _R6).exists(), 'use a fresh D: tmp result path')
    _require(not (Path.home() / '.platformio').exists(), 'unapproved user profile cache')
    archives = _frozen()
    report, r6 = _baseline(out)
    previous, windows = phase_b._phase_a(out, reuse, report)
    _require(previous['ok'] is True, 'Phase 3A engineering regression')
    previous['modules'] = _modules(out)
    previous['builds'] = 'v3-firmware-builds.json'
    previous['revalidated_retained_builds'] = reuse is not None
    # The Phase 3A CAD check reads its archived sources in place.
    cad, = (row for row in previous['engineering'] if row['evidence'] == phase_a.RECEIPT)
    cad['evidence'] = 'cad-q1-q2.json'
    cad['sha256'] = _write(out / cad['evidence'], dict(
        ok=cad['status'] == 'PASS', source=(phase_a.ARCHIVE / phase_a.RECEIPT).relative_to(ROOT).as_posix(),
        source_sha256=previous['cad_receipt_sha256'], library_sha256=previous['modules']['library_sha256']))

    checks = []

    def gate(filename, result):
        digest = _write(out / filename, result)
        number = len(checks) + 2
        label = f'V3M2-{number:02d}_{phase_b.GATES[number - 1]}'
        _require(result['ok'] is True, f'{label}: see {filename}')
        checks.append(dict(gate=label, status='PASS', evidence=filename, sha256=digest))

    phase_b._engineering(out, gate)
    _require(len(checks) == 5, 'incomplete Phase 3B engineering checks')
    return dict(ok=True, base=BASE, archives=archives, r6=r6, phase_a=previous,
                phase_b=dict(ok=True, engineering=checks)), windows


if __name__ == '__main__':
    raise SystemExit(_run_frozen())
