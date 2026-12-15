"""Bind M3 coverage to the same Ubuntu pytest invocation and main push as M2."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from xml.etree import ElementTree

from tools import verify_v3_m2 as m2
from tools.eda_boundary.repository_check import M3_REPLAY, m3_coverage, m3_files
from tools.verify_v3_m0_m1 import _require


_PREFIX = 'WISH2CARE-M3-JUNIT '
_SMOKE = 'test_freerouting_dsn_to_ses_smoke'
_REASON = 'FreeRouting native CLI is a Windows-only local R1 dependency'


def valid_coverage(receipt, files):
    return (all(type(receipt.get(key)) is int for key in ('passed', 'm3_passed', 'failed', 'errors'))
            and receipt['failed'] == receipt['errors'] == 0
            and files and receipt.get('m3_files') == files and receipt.get('m3_replay') == M3_REPLAY
            and len(files) <= receipt['m3_passed'] <= receipt['passed']
            and isinstance(receipt.get('junit_sha256'), str)
            and re.fullmatch('[a-f0-9]{64}', receipt['junit_sha256']) is not None)


def ci_receipt(path: Path):
    """Record Linux coverage without counting pytest subtests as extra test cases."""
    _require(sys.platform == 'linux', 'Linux pytest receipt required')
    data = path.read_bytes()
    suite, = ElementTree.fromstring(data).iter('testsuite')
    _require(suite.get('errors') == suite.get('failures') == '0'
             and suite.find('.//error') is None and suite.find('.//failure') is None,
             'failed Linux tests')
    cases = suite.findall('testcase')
    skipped = []
    for case in suite.findall('testcase[skipped]'):
        classname = case.get('classname', '').removeprefix('tests.')
        name = case.get('name')
        skip = case.find('skipped')
        _require(not skipped and (classname, name) == ('test_toolchain_and_runners', _SMOKE)
                 and skip.get('type') == 'pytest.skip' and skip.get('message') == _REASON,
                 f'unexpected Linux skip: {classname}.{name}')
        skipped.append(name)
    _require(suite.get('skipped') == str(len(skipped)) and len(suite.findall('.//skipped')) == len(skipped),
             'inconsistent Linux skip count')
    coverage = m3_coverage(cases, m2.ROOT)
    receipt = dict(head=m2._git('rev-parse', 'HEAD'), junit_sha256=sha256(data).hexdigest(),
                   passed=len(cases) - len(skipped), skipped=skipped, errors=0, failed=0, **coverage)
    print(_PREFIX + json.dumps(receipt, separators=(',', ':')))


def ubuntu(head: str) -> dict:
    """Require both JUnit receipts from the same successful, timed GitHub test job."""
    _require(re.fullmatch('[a-f0-9]{40}', head), 'full commit SHA required')
    run = m2._ubuntu(head)
    proof = run['pytest']
    logs = m2._run('gh', 'api', f"repos/{m2.REPOSITORY}/actions/jobs/{run['job']}/logs")
    receipt, = (json.loads(line.split(_PREFIX, 1)[1]) for line in logs.splitlines() if _PREFIX in line)
    _require(all(type(proof[key]) is int for key in ('passed', 'm2_passed', 'errors', 'failed'))
             and all(receipt.get(key) == proof[key] for key in
                     ('head', 'junit_sha256', 'passed', 'skipped', 'errors', 'failed'))
             and proof['skipped'] in ([], [_SMOKE]), 'M2 and M3 must cover the same Linux JUnit run')
    _require(valid_coverage(receipt, m3_files(m2.ROOT))
             and receipt['m3_passed'] <= proof['passed'] - proof['m2_passed'], 'wrong M3 CI coverage')
    proof.update({key: receipt[key] for key in ('m3_passed', 'm3_files', 'm3_replay')})
    return run


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ci-receipt', required=True, type=Path, help='Ubuntu pytest JUnit XML')
    ci_receipt(parser.parse_args().ci_receipt)
