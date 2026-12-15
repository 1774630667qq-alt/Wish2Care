"""Compile solved M1 boards in a fresh, path-bound EasyEDA folder project."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import tempfile

from eda_adapter.family_builder import _guard
from tools.eda_boundary import v3_cad_qualification as cad
from tools.eda_boundary.v3_cad_qualification import _need, _sha
from tools.eda_boundary.v3_elib import DEFAULT_ELIB
from tools.eda_boundary.validate_eprj3_bundle import TYPES, validate_bundle
from . import pcb_compiler as pc, sch_compiler as sc
from .import_proof import _import_status
from .netlist import board_parts, checked_bom
from .parity import parity
from .preflight import validate_family
from .route_proof import _drc
from .sessions import _project_name


# The consistency barrier covers every open schematic tab. Retire the last
# saved sheet only after focus has moved to another document of this project.
_PAGE_TAB = '''
if(a.previous){
    check(a.previous!==tabId,'active document');
    check(await D.closeDocument(a.previous),'closing previous saved page');
}
return tabId;
'''


def _write(path, data):
    raw = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode() + b'\n'
    _need(len(raw) <= 500_000, f'{path.name}: receipt exceeds 500 KB')
    path.write_bytes(raw)


def _editor():
    digest = _sha(cad.EDITOR)
    _need(digest == cad.AUDITED_CLI_SHA, 'editor digest')
    doctor = cad._cli('doctor')
    mode = cad._cli('mode', 'query')['mode']
    _need(doctor['connected'] and doctor['versionMatch'] and doctor['bridgeVersion'].startswith('4.1.126.')
          and mode == 'OFFLINE', 'offline EasyEDA 4.1.126 required')
    return dict(app_sha256=digest, version=doctor['bridgeVersion'], mode=mode, sessions=[])


def _tree(call, project, count, create):
    tree = call(cad._TREE, name=project.stem, create=create, count=count)
    created = tree.pop('created', None)
    _need(len(tree['boards']) == count and (not create or count == 1 or created in {b['name'] for b in tree['boards']}),
          'unexpected project tree')
    return tree


def _document(call, pid, board, kind):
    context = dict(pid=pid, doc=board[kind], pcb=kind == 'pcb')
    _need(call(cad._OPEN, **context), f'could not focus {kind}')

    def execute(code, **params):
        return call(cad._GUARD + code, **context, **params)

    return execute


def _image(execute, path):
    size = execute(cad._PNG, path=str(path))
    _need(size == path.stat().st_size > 0, 'incomplete native PNG')
    return _sha(path)


def _paths(work, board):
    paths = {}
    wanted = {board['page'], board['pcb']}
    for path in work.rglob('*'):
        if path.suffix in ('.esch2', '.epcb2'):
            kind = TYPES[path.suffix][1]
            head, = (v for h, v in cad.effective_records(path, kind) if h['type'] == 'DOCHEAD')
            if head['uuid'] in wanted:
                paths[head['uuid']] = path
    return paths[board['page']], paths[board['pcb']]


def _schematic_drc(execute):
    drc = execute(cad._DRC)
    _need(drc == dict(stable=True, strict=True, findings=[]), drc)
    return drc


def _schematic(call, pid, board, folder, parts, devices, previous):
    folder.mkdir()
    execute = _document(call, pid, board, 'page')
    tab = execute(_PAGE_TAB, previous=previous)
    result = dict(sch=sc.compile_schematic(execute, parts, devices))
    result['sch_drc'] = _schematic_drc(execute)
    print('NATIVE SCH', folder.name, len(parts), result['sch_drc'], file=sys.stderr, flush=True)
    return result, tab


def _compile(call, pid, board, work, folder, scratch, parts, devices, result):
    execute = _document(call, pid, board, 'pcb')
    result['imported'] = execute(cad._IMPORT, sch=board['sch'])
    _import_status(result['imported'], len(parts))
    sheet, pcb = _paths(work, board)
    result['initial'] = execute(pc.READ_PCB)
    result['initial_parity'] = parity(sheet, pcb, parts, devices, result['initial'])
    _write(folder / 'board.json', result)
    print('NATIVE import', folder.name, result['initial_parity'], file=sys.stderr, flush=True)
    warm = result['pcb'] = pc.compile_pcb(execute, parts, pcb, folder, scratch)
    _write(folder / 'board.json', result)
    print('NATIVE PCB', folder.name, warm['ground'], str(warm['drc'])[:500], file=sys.stderr, flush=True)
    _need(warm['ground']['ok'], 'incomplete or unsafe ground')
    _drc(warm['drc'], 'warm')
    _need(parity(sheet, pcb, parts, devices, warm['dom']) == result['initial_parity'], 'routed PCB mismatch')


def _reopen(call, pid, board, folder, previous):
    execute = _document(call, pid, board, 'page')
    tab = execute(_PAGE_TAB, previous=previous)
    cold = dict(sch_drc=_schematic_drc(execute), sch_parts=execute(sc._READ))
    images = cold['images'] = {'sheet.png': _image(execute, folder / 'sheet.png')}
    execute = _document(call, pid, board, 'pcb')
    cold['dom'] = execute(pc.READ_PCB)
    cold['drc'] = execute(pc.DRC)
    _drc(cold['drc'], 'cold')
    images['pcb.png'] = _image(execute, folder / 'pcb.png')
    cold['manufacturing'] = pc.export_board(execute, folder)
    print('NATIVE cold', folder.name, cold['drc'], file=sys.stderr, flush=True)
    return cold, tab


def _capture(ir, output, name, zones, scratch):
    parts = {z: board_parts(ir, z) for z in zones}
    devices = checked_bom({(z, ref): part for z, rows in parts.items() for ref, part in rows.items()})
    report = _editor()
    report['zones'] = zones
    digest = sha256()
    with DEFAULT_ELIB.open('rb') as src:
        while block := src.read(1024 * 1024):
            digest.update(block)
    report['library'] = dict(ok=True, sha256=digest.hexdigest(), parts=devices)
    work, evidence = output / 'native' / name, output / 'evidence' / name
    project = work / (name + '.eprj3')
    output.mkdir(parents=True)
    work.mkdir(parents=True)
    evidence.mkdir(parents=True)
    _write(evidence / 'family.json', ir)
    report['bootstrap'] = cad.empty_project(project, next(iter(devices)))
    boards = {}
    try:
        with cad._session(report, project) as call:
            tree = report['tree'] = _tree(call, project, len(zones), True)
            previous = None
            for zone, board in zip(zones, tree['boards'], strict=True):
                boards[zone], previous = _schematic(call, tree['uuid'], board, evidence / zone,
                                                    parts[zone], devices, previous)
            for zone, board in zip(zones, tree['boards'], strict=True):
                _compile(call, tree['uuid'], board, work, evidence / zone, scratch / zone,
                         parts[zone], devices, boards[zone])
        report['format'] = {p.relative_to(work).as_posix(): cad._format(p)
                            for p in sorted(work.rglob('*')) if p.suffix in TYPES}
        report['project_sha256'] = _sha(project)
        report['bundle'] = validate_bundle(work)
        _need(report['bundle']['ok'], report['bundle'])
        with cad._session(report, project) as call:
            report['cold_tree'] = _tree(call, project, len(zones), False)
            _need(report['cold_tree'] == tree, 'cold project tree mismatch')
            previous = None
            for zone, board in zip(zones, tree['boards'], strict=True):
                boards[zone]['cold'], previous = _reopen(call, tree['uuid'], board, evidence / zone, previous)
                _write(evidence / zone / 'board.json', boards[zone])
    finally:
        report['remaining_cli'] = cad.registry_evidence()['remaining_cli']
        _write(evidence / 'project.json', report)


def build_native(ir: dict, output: Path, *, name=None, boards=None) -> dict:
    """Keep intermediates on D: and qualify the same bytes that the user will receive."""
    output = _guard(Path(output))
    _need(not output.exists(), 'use a new output directory')
    available = validate_family(ir)
    zones = list(available if boards is None else boards)
    _need(zones and len(set(zones)) == len(zones) and set(zones) <= set(available)
          and all(re.fullmatch('[a-z][a-z0-9_]*', z) for z in zones), 'invalid board selection')
    if name is None:
        name = 'wish2care_' + '_'.join(zones)
    _need(_project_name(name) and re.fullmatch(r'[\w-]+', name), 'invalid native project name')
    with tempfile.TemporaryDirectory(dir=cad.TMP, prefix='m3-router-') as scratch:
        _capture(ir, output, name, zones, Path(scratch))
    from .archive import verify_build
    return verify_build(output, name)
