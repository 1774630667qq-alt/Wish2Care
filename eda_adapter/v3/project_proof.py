"""Bind M3 build and cold-reopen trees to the archived EasyEDA folder project."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import re
from stat import FILE_ATTRIBUTE_REPARSE_POINT, S_ISDIR, S_ISREG

from tools.eda_boundary.validate_eprj3_bundle import UUID, validate_bundle


_DIGEST = re.compile('[0-9a-f]{64}')
_REGISTRIES = ('boards', 'schematics', 'sheets', 'pcbs', 'panels')
_AUXILIARY = ('blockSymbols', 'simSchematics', 'simulations')


def _need(condition, message):
    if not condition:
        raise ValueError(message)


def _inventory(folder):
    # Check links before descent, including Windows directory junctions.
    files = set()
    pending = [folder]
    while pending:
        path = pending.pop()
        stat = path.lstat()
        if getattr(stat, 'st_file_attributes', 0) & FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f'linked native path: {path}')
        if S_ISDIR(stat.st_mode):
            pending.extend(path.iterdir())
        elif S_ISREG(stat.st_mode):
            files.add(path.relative_to(folder).as_posix())
        else:
            raise ValueError(f'expected regular native file: {path}')
    return files


def _unique(pairs):
    row = dict(pairs)
    _need(len(row) == len(pairs), 'duplicate project registry key')
    return row


def _descriptor(folder, report):
    project = folder / (folder.name + '.eprj3')
    raw = project.read_bytes()
    _need(sha256(raw).hexdigest() == report['project_sha256'], 'project SHA-256')
    doc = json.loads(raw, object_pairs_hook=_unique)
    profile = doc['profile']
    owner = doc['owner_uuid']
    _need(doc['name'] == folder.name and doc['format'] == 'folder' and doc['boards'] == [], 'folder project identity')
    _need(UUID.fullmatch(owner) and profile['owner'] == {'uuid': owner}, 'project owner')
    _need(doc['default_sheet'] and doc['default_sheet'] == doc['config']['defaultSheet'], 'default sheet device')
    _need(profile.keys() == {*_REGISTRIES, *_AUXILIARY, 'owner'} and all(profile[k] == {} for k in _AUXILIARY),
          'unclaimed project registry')

    # Replay empty_project's original byte order without opening the editor or its library.
    empty = {k: {} for k in (*_REGISTRIES, *_AUXILIARY)}
    empty['owner'] = profile['owner']
    blank = dict(name=folder.name, creator_uuid=owner, modifier_uuid=owner, owner_uuid=owner,
                 format='folder', ticket=1, g_ticket=1, boards=[], config={'settings': {}}, profile=empty)
    digest = sha256(json.dumps(blank, separators=(',', ':')).encode()).hexdigest()
    bootstrap = report['bootstrap']
    _need(bootstrap['saved'] is True and bootstrap['sha256'] == digest, 'empty project bootstrap')
    return profile


def _bind(folder, profile, report, bundle):
    tree, zones = report['tree'], report['zones']
    _need(tree.keys() == {'uuid', 'boards'} and _DIGEST.fullmatch(tree['uuid']) and tree == report['cold_tree'],
          'invalid or changed cold project tree')
    boards = tree['boards']
    _need(isinstance(boards, list) and isinstance(zones, list) and zones and len(set(zones)) == len(zones) == len(boards)
          and all(re.fullmatch(r'[\w-]+', zone) for zone in zones), 'invalid or duplicate project zones')
    for field, section in zip(('board', 'sch', 'page', 'pcb'), _REGISTRIES):
        ids = {b[field] for b in boards}
        _need(len(ids) == len(boards) and ids == profile[section].keys(), f'incomplete {section} registry')
    names = [b['name'] for b in boards]
    _need(names == sorted(set(names)), 'unexpected project board order')

    # The editor supplies one project-wide panel alongside the first blank board.
    panel, = profile['panels'].values()
    paths = {row['uuid']: row['path'] for row in bundle['files']}
    _need(paths[panel['uuid']] == f"panel/{panel['title']}.epan2", 'panel path')
    result = {}
    for zone, b in zip(zones, boards):
        board = profile['boards'][b['board']]
        sch = profile['schematics'][b['sch']]
        page = profile['sheets'][b['page']]
        pcb = profile['pcbs'][b['pcb']]
        _need(b.keys() == {'name', 'board', 'sch', 'page', 'pcb'} and board['title'] == b['name']
              and sch['board'] == pcb['board'] == b['board'] and page['schematic_uuid'] == b['sch']
              and not pcb.get('parent_uuid'), f'{zone}: board UUID association')
        root = f"sch/{sch['name']}"
        _need(paths[b['sch']] == f"{root}/{sch['name']}.ecfg" and paths[b['page']] == f"{root}/{page['title']}.esch2"
              and paths[b['pcb']] == f"pcb/{pcb['title']}.epcb2", f'{zone}: native document path')
        result[zone] = folder / paths[b['page']], folder / paths[b['pcb']]
    return result


def _summary(summary):
    counts = [summary[k] for k in ('error', 'warning', 'info')]
    codes = summary['byCode'].values()
    return (all(type(n) is int and n >= 0 for n in counts) and all(type(n) is int and n > 0 for n in codes)
            and sum(counts) == sum(codes))


def _format(path, receipt):
    raw, strict, edits = receipt['raw'], receipt['strict'], receipt['defaults']
    _need(receipt['ok'] is True and _summary(strict) and strict['error'] == strict['warning'] == 0,
          f'{path}: strict format validation')
    _need(_summary(raw) and _DIGEST.fullmatch(receipt['raw_sha256']) and type(edits) is int and edits >= 0
          and (edits > 0) == (receipt['raw_sha256'] != receipt['sha256'])
          and (raw['error'] or raw['warning'] if edits else raw == strict), f'{path}: normalization receipt')
    digest = sha256()
    with path.open('rb') as source:
        while chunk := source.read(128 * 1024):
            digest.update(chunk)
    _need(receipt['sha256'] == digest.hexdigest(), f'{path}: document SHA-256')


def verify_project(folder: Path, report: dict) -> dict[str, tuple[Path, Path]]:
    """Return each zone's verified sheet and PCB in the recorded board order."""
    try:
        files = _inventory(folder)
        project = folder.name + '.eprj3'
        _need(project in files, 'project filename must match folder')
        profile = _descriptor(folder, report)
        documents = files - {project}
        _need(documents == report['format'].keys() == {row['path'] for row in report['bundle']['files']},
              'native file coverage')
        for name in sorted(documents):
            _format(folder / name, report['format'][name])
        bundle = validate_bundle(folder)
        _need(bundle['ok'] and report['bundle']['ok'] is True and bundle == report['bundle'], 'native bundle mismatch')
        for row in bundle['files']:
            _need(row['docType'] == 'SCH' or row['has_canvas'], f"{row['path']}: missing canvas")
        return _bind(folder, profile, report, bundle)
    except (AttributeError, KeyError, OSError, TypeError) as exc:
        raise ValueError(f'malformed native project: {exc}') from exc
