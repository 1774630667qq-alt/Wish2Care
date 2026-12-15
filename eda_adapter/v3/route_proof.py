"""Replay M3 routing and finished-board evidence from a portable archive."""
from __future__ import annotations

from hashlib import sha256
from math import isfinite
from pathlib import Path
import re

from shapely.errors import GEOSException

from tools.eda_boundary.pour_clearance import measure_pours
from . import dynamic_freerouting as router
from .board_proof import verify_board
from .fabrication import manufacturing
from .gnd_continuity import audit_ground
from .macro_placer import check_layout, place
from .silk import plan_silk


def _need(condition, message):
    if not condition:
        raise ValueError(message)


def _matches(saved, replay):
    # JSON booleans must not stand in for counts (or vice versa).
    if type(saved) is not type(replay):
        return False
    if isinstance(replay, dict):
        return saved.keys() == replay.keys() and all(_matches(saved[k], v) for k, v in replay.items())
    if isinstance(replay, list):
        return len(saved) == len(replay) and all(_matches(a, b) for a, b in zip(saved, replay))
    return saved == replay


def _drc(row, phase):
    rats = row['rats']
    _need(row['strict'] is True and row['drc'] == [] and type(rats['total']) is int and rats['total'] == 0
          and rats['items'] == [] and rats['hasMore'] is False, f'{phase} PCB DRC or ratlines')
    return {'strict': row['strict'], 'drc': row['drc'], 'rats': {'total': rats['total']}}


def _attempts(attempts, layout):
    _need(isinstance(attempts, list) and 1 <= len(attempts) <= 3 and type(layout['attempt']) is int
          and layout['attempt'] == len(attempts) - 1, 'placement and routing attempt count disagree')
    for i, trial in enumerate(attempts):
        final = i == layout['attempt']
        hashes, evidence = trial['sha256s'], trial['evidence']
        elapsed = evidence['elapsed_s']
        _need(trial['ok'] is final and type(elapsed) in (int, float) and isfinite(elapsed) and elapsed >= 0
              and 'dsn' in hashes and all(re.fullmatch('[0-9a-f]{64}', h) for h in hashes.values()),
              f'invalid FreeRouting attempt {i}')
        if not final:
            _need(isinstance(trial['error'], str) and trial['error'].strip() and 'ses' not in hashes,
                  f'missing failure evidence for routing attempt {i}')
    winner = attempts[-1]
    hashes, evidence = winner['sha256s'], winner['evidence']
    _need('error' not in winner and hashes.keys() == {'dsn', 'compensated', 'raw', 'log', 'ses'}
          and evidence['flags'] == list(router._FLAGS)
          and type(evidence['router_exit']) is int and evidence['router_exit'] == 0
          and type(evidence['raw_lines']) is int and evidence['raw_lines'] >= winner['counts']['lines']
          and type(evidence['restored_widths']) is int and 0 <= evidence['restored_widths'] <= evidence['raw_lines'],
          'incomplete FreeRouting success evidence')
    return winner


def _routing(parts, warm, dsn, ses):
    layout, attempts = warm['layout'], warm['attempts']
    winner = _attempts(attempts, layout)
    hashes = winner['sha256s']
    source, projected = dsn.read_bytes(), ses.read_bytes()
    _need(sha256(source).hexdigest() == hashes['dsn'] and sha256(projected).hexdigest() == hashes['ses'],
          'DSN or projected SES digest mismatch')
    channels = check_layout(parts, layout)
    _need(channels['ok'] and channels['max_utilization'] <= .75
          and _matches(layout, place(parts, attempt=layout['attempt'])), 'macro placement or channel evidence drift')
    _need(_matches(warm['silk'], plan_silk(parts, layout)), 'silkscreen plan drift')

    text = source.decode('utf-8-sig')
    replay = router.audit_session(text, projected.decode('utf-8-sig'), layout)
    _need(replay.pop('compensated') == hashes['compensated'], 'compensated DSN digest mismatch')
    _need(replay['ok'] and _matches(winner['counts'], replay['counts'])
          and _matches(winner['summary'], replay['summary']), 'projected SES audit disagrees with routing evidence')
    channels['cuts'] = len(channels['cuts'])
    return dict(replay, attempts=len(attempts), channels=channels, sha256s=hashes,
                raw_lines=winner['evidence']['raw_lines'], restored_widths=winner['evidence']['restored_widths'])


def _ground(pcb, recorded):
    ground = audit_ground(pcb)
    _need(ground['ok'] and _matches(recorded, ground), 'ground continuity or saved ground evidence mismatch')
    pours = measure_pours(pcb)
    _need(pours['ok'], 'solved GND pour clearance below 6 mil')
    # Use string layer keys for a lossless JSON round trip. Apply the gate
    # before rounding the reported distances, as in audit_ground.
    pours['layers'] = {str(k): dict(v, lower_mil=round(v['lower_mil'], 9)) for k, v in pours['layers'].items()}
    return ground, pours


def verify_route(folder: Path, pcb: Path, parts: dict, report: dict) -> tuple[dict, dict]:
    """Verify a board.json payload against its saved PCB and adjacent exports offline."""
    try:
        warm, cold = report['pcb'], report['cold']
        drc = _drc(warm['drc'], 'warm')
        cold_drc = _drc(cold['drc'], 'cold')
        dsn, ses = folder / 'board.dsn', folder / 'projected.ses'
        routing = _routing(parts, warm, dsn, ses)
        grid = router.audit_grid(pcb)
        _need(grid['ok'], 'off-grid or invalid native PCB copper')
        routing['grid'] = grid
        layout, stitches = warm['layout'], warm['stitches']
        _need(isinstance(stitches, list), 'invalid GND stitch list')
        board = verify_board(pcb, layout, dsn, ses, stitches, warm['trims'])
        counts = routing['counts']
        _need(board['ok'] and board['lines'] == grid['lines'] and board['vias'] == grid['vias']
              and board['ses_lines'] == counts['lines'] and board['ses_vias'] == counts['vias']
              and board['dsn_pads'] + board['dsn_holes'] == counts['pins'], 'inconsistent native and router copper counts')
        output = manufacturing(folder, parts, layout)
        _need(output['ok'], f"manufacturing validation failed: {output['errors']}")
        _need(output['sha256'] == cold['manufacturing'], 'cold manufacturing digest mismatch')
        _need(output['components'] == output['placements'] == board['components'] == len(parts)
              and output['gerber']['probe_pads'] == board['dsn_pads']
              and output['gerber']['drills']['PTH_Through_Via'] == board['vias'], 'manufacturing inventory mismatch')
        ground, pours = _ground(pcb, warm['ground'])
        board.update(nets=counts['nets'], ground=ground, pours=pours, manufacturing=output, drc=drc, cold_drc=cold_drc)
        return routing, board
    except (KeyError, IndexError, AttributeError, TypeError, ArithmeticError, OSError, GEOSException) as exc:
        raise ValueError(f'malformed route evidence: {exc}') from exc
