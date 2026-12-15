"""Offline validation of M3's path-bound build and cold-reopen receipts."""
from __future__ import annotations

import re

from tools.eda_boundary.native_r6_review import CLI


_REGISTRY = {'remaining_cli', 'external_paths_sha256', 'unidentified', 'active_cli'}
_SESSION = _REGISTRY | {'before', 'origin', 'headless', 'project', 'session_sha256', 'calls', 'status'}


def _project_name(name: str) -> bool:
    # The project is both a directory and a file stem on Windows, even on Linux CI.
    return (isinstance(name, str) and bool(name) and not name.endswith((' ', '.'))
            and not re.search(r'[\x00-\x1f<>:"/\\|?*]', name)
            and not re.fullmatch(r'CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]',
                                 name.partition('.')[0].rstrip(), re.IGNORECASE))


def _digest(value: str) -> bool:
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value) is not None


def _zero(value: int) -> bool:
    return type(value) is int and value == 0


def _external(snapshot: dict) -> int:
    paths = snapshot['external_paths_sha256']
    active = snapshot['active_cli']
    if not (_zero(snapshot['remaining_cli']) and _zero(snapshot['unidentified'])
            and type(active) is int and isinstance(paths, list) and active == len(paths)
            and all(_digest(path) for path in paths)
            and all(paths[i - 1] <= paths[i] for i in range(1, active))):
        raise ValueError('local, unidentified or unaccounted CLI session')
    return active


def session_proof(projects: dict) -> dict:
    """Verify the two ordered _session receipts per project and return counts only."""
    if not isinstance(projects, dict) or not projects or not all(map(_project_name, projects)):
        raise ValueError('expected safe native project names')
    seen = set()
    summary = {}
    for name in sorted(projects):
        report = projects[name]
        if not (isinstance(report, dict) and report.get('app_sha256') == CLI and report.get('mode') == 'OFFLINE'
                and isinstance(report.get('version'), str) and re.fullmatch(r'4\.1\.126\.[A-Za-z0-9_-]+', report['version'])
                and _zero(report.get('remaining_cli'))):
            raise ValueError('invalid offline editor or project postflight')
        sessions = report.get('sessions')
        if not isinstance(sessions, list) or len(sessions) != 2:
            raise ValueError('expected build and cold reopen sessions')
        summary[name] = {}
        for phase, row in zip(('build', 'cold'), sessions):
            # _session nests the preflight but merges the postflight into the row.
            if not (isinstance(row, dict) and row.keys() == _SESSION
                    and isinstance(row['before'], dict) and row['before'].keys() == _REGISTRY):
                raise ValueError('invalid session receipt fields')
            if not (row['project'] == name + '.eprj3' and row['origin'] == 'cli'
                    and row['headless'] is False and row['status'] == 'closed'):
                raise ValueError('expected closed visible CLI session for this project')
            sid = row['session_sha256']
            if not _digest(sid) or sid in seen:
                raise ValueError('invalid or reused session digest')
            seen.add(sid)
            calls = row['calls']
            if not isinstance(calls, list) or not calls or not all(map(_digest, calls)):
                raise ValueError('missing or invalid invocation digests')
            summary[name][phase] = dict(calls=len(calls), external_before=_external(row['before']),
                                        external_after=_external(row))
    return dict(ok=True, owned=len(seen), closed=len(seen), remaining_cli=0, projects=summary)
