"""Check the ownership boundary without opening or operating an editor."""
from pathlib import PureWindowsPath

import pytest

from tools.eda_boundary.v3_cad_qualification import _identity, registry_evidence


PROJECT = 'D:/Wish2Care_Toolchains/tmp/sample/sample.eprj3'


def entry(sid, path, **changes):
    row = dict(sessionId=sid, path=path, renderId='renderer-' + sid, headless=False, origin='cli', status='alive')
    return {**row, **changes}


def test_parallel_foreign_project_is_preserved_and_does_not_block_postflight():
    own = entry('ours', PROJECT)
    outside = entry('other', 'E:/Wish2Care-other/drawing.eprj2')
    rows = [outside, entry('user', PROJECT, origin='user'), own]
    assert _identity(own, {'other', 'user'}, rows, PureWindowsPath(PROJECT)) == 'ours'
    assert registry_evidence(rows)['remaining_cli'] == 1
    own['status'] = 'closed'
    proof = registry_evidence(rows)
    assert proof['remaining_cli'] == 0 and proof['active_cli'] == len(proof['external_paths_sha256']) == 1
    assert outside['path'] not in str(proof)


@pytest.mark.parametrize('change', [dict(origin='user'), dict(path='E:/other/demo.eprj3'), dict(headless=True),
                                    dict(renderId='different'), dict(status='closed'), dict(sessionId='other')])
def test_session_reassignment_cannot_authorize_an_invoke_or_close(change):
    own = entry('ours', PROJECT)
    with pytest.raises(ValueError):
        _identity(own, set(), [{**own, **change}], PROJECT)
    with pytest.raises(ValueError):
        _identity(own, {'ours'}, [own], PROJECT)


def test_registry_scopes_case_and_normalizes_parent_segments():
    proof = registry_evidence([entry('a', 'e:/WISH2CARE/sub/test.eprj3'), entry('b', 'D:/x/../Wish2Care_Toolchains/a'),
                               entry('c', 'E:/Wish2Care/../independent/test.eprj3'), entry('d', '')])
    assert proof['remaining_cli'] == 2 and proof['unidentified'] == 1
    assert len(proof['external_paths_sha256']) == 1
