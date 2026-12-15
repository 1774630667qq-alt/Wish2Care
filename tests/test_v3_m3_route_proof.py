"""Mutation checks against the delivered T1 board and its native routing evidence."""
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil

import pytest

from eda_adapter.v3.netlist import board_parts
from eda_adapter.v3.route_proof import verify_route


_ARCHIVE = Path(__file__).resolve().parents[1] / 'artifacts/v3/043-m3-native-macro-cad'


@pytest.fixture
def board():
    folder = _ARCHIVE / 'evidence/t1_bedside/bedside'
    pcb, = (_ARCHIVE / 'native/t1_bedside/pcb').glob('*.epcb2')
    family = json.loads((folder.parent / 'family.json').read_bytes())
    return folder, pcb, board_parts(family, 'bedside'), json.loads((folder / 'board.json').read_bytes())


def test_relocated_board_has_compact_replayable_receipts(board, tmp_path):
    folder, pcb, parts, report = board
    expected = verify_route(*board)
    relocated = tmp_path / 'portable'
    relocated.mkdir()
    for name in ('board.dsn', 'projected.ses', 'bom.csv', 'pnp.csv', 'gerber.zip', 'board.json'):
        shutil.copyfile(folder / name, relocated / name)
    copy = tmp_path / pcb.name
    shutil.copyfile(pcb, copy)
    routing, finished = verify_route(relocated, copy, parts, report)
    assert (routing, finished) == expected
    for receipt in expected:
        encoded = json.dumps(receipt, allow_nan=False).encode('utf-8')
        assert len(encoded) < 20_000 and json.loads(encoded) == receipt and receipt['ok'] is True
    assert finished['nets'] == len({n for part in parts.values() for n in part['pins'].values() if n})
    assert finished['components'] == len(parts)
    assert finished['vias'] == routing['counts']['vias'] + finished['stitches']
    assert finished['ground']['components'] == 1 and finished['ground']['floating_islands'] == 0
    assert finished['pours']['layers'].keys() == {'1', '2'}
    assert min(row['lower_mil'] for row in finished['pours']['layers'].values()) >= 6


@pytest.mark.parametrize('stage', ['pcb', 'cold'])
@pytest.mark.parametrize('field, value', [('strict', 1), ('drc', [{'warning': 'spacing'}]),
                                          ('total', 1), ('total', False), ('items', [{}]), ('hasMore', True)])
def test_strict_drc_and_complete_zero_ratlines_are_required(board, stage, field, value):
    drc = board[-1][stage]['drc']
    target = drc if field in ('strict', 'drc') else drc['rats']
    target[field] = value
    with pytest.raises(ValueError, match='PCB DRC or ratlines'):
        verify_route(*board)


@pytest.mark.parametrize('field, value', [('router_exit', 1), ('router_exit', False), ('raw_lines', 0)])
def test_success_flag_cannot_override_failed_route(board, field, value):
    board[-1]['pcb']['attempts'][-1]['evidence'][field] = value
    with pytest.raises(ValueError, match='FreeRouting'):
        verify_route(*board)


def test_success_followed_by_undeclared_reroute(board):
    warm = board[-1]['pcb']
    warm['attempts'].append(warm['attempts'][-1])
    warm['layout']['attempt'] += 1
    with pytest.raises(ValueError, match='attempt'):
        verify_route(*board)


def test_channel_and_silk_claims_are_rebuilt(board):
    warm = board[-1]['pcb']
    cut = warm['layout']['channels']['cuts'][0]
    cut['capacity'] += 1
    with pytest.raises(ValueError, match='channel'):
        verify_route(*board)
    cut['capacity'] -= 1
    next(iter(warm['silk'].values()))['x'] += 1
    with pytest.raises(ValueError, match='silkscreen'):
        verify_route(*board)


def test_rehashed_session_with_off_grid_vertex(board, tmp_path):
    folder, pcb, parts, report = board
    shutil.copyfile(folder / 'board.dsn', tmp_path / 'board.dsn')
    data = (folder / 'projected.ses').read_bytes()
    changed, count = re.subn(rb'(\(path\s+\w+\s+\d+\s+)(\d+)',
                             lambda m: m[1] + str(int(m[2]) + 1).encode('ascii'), data, count=1)
    assert count == 1
    (tmp_path / 'projected.ses').write_bytes(changed)
    report['pcb']['attempts'][-1]['sha256s']['ses'] = sha256(changed).hexdigest()
    with pytest.raises(ValueError, match='projected SES audit'):
        verify_route(tmp_path, pcb, parts, report)


def test_original_dsn_digest_cannot_substitute_for_compensation(board):
    hashes = board[-1]['pcb']['attempts'][-1]['sha256s']
    hashes['compensated'] = hashes['dsn']
    with pytest.raises(ValueError, match='compensated DSN'):
        verify_route(*board)


def test_stale_metrics_do_not_certify_the_archived_copper(board):
    board[-1]['pcb']['attempts'][-1]['counts']['nets'] += 1
    with pytest.raises(ValueError, match='projected SES audit'):
        verify_route(*board)


def test_cold_manufacturing_digest_is_bound_to_the_export(board):
    cold = board[-1]['cold']['manufacturing']
    cold['gerber.zip'] = cold['bom.csv']
    with pytest.raises(ValueError, match='manufacturing digest'):
        verify_route(*board)


def test_claimed_clearance_must_match_the_actual_ground_measurement(board):
    board[-1]['pcb']['ground']['min_clearance_mil'] += 1
    with pytest.raises(ValueError, match='ground'):
        verify_route(*board)
