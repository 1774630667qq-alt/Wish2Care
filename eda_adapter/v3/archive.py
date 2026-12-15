"""Replay native greenfield builds from saved sources without an editor or FreeRouting."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from tools.eda_boundary.v3_cad_qualification import TMP, _need
from tools.eda_boundary.v3_elib import DEFAULT_ELIB
from wish2care.v3.modules import _ELIB
from .fitted_firmware import fitted_firmware
from .image_proof import verify_images
from .import_proof import verify_import
from .macro_placer import footprint
from .netlist import _roles, board_parts, checked_bom, native_families
from .physics_proof import verify_physics
from .preflight import validate_family
from .project_proof import _inventory, _unique, verify_project
from .routability import verify_benchmark
from .route_proof import _matches, verify_route
from .sessions import session_proof
from .silk_proof import verify_silk


_PROJECTS = {'t1_bedside': ('T1', ['bedside']), 't2_wireless': ('T2', ['bathroom', 'bedside']),
             't4_kitchen': ('T4', ['kitchen'])}
_EXPORTS = ('board.json', 'board.dsn', 'projected.ses', 'sheet.png', 'pcb.png', 'bom.csv', 'pnp.csv', 'gerber.zip')
_SECTIONS = ('schematics', 'parity', 'routing', 'boards', 'physics')


def _read(path):
    _need(0 < path.stat().st_size <= 500_000, f'invalid receipt size: {path.name}')
    return json.loads(path.read_bytes(), object_pairs_hook=_unique)


def _library(parts, library):
    records = library['parts']
    _need(library['ok'] is True and re.fullmatch('[0-9a-f]{64}', library['sha256'])
          and records.keys() == {p['sku'] for p in parts.values()}, 'incomplete fitted elib coverage')
    for part in parts.values():
        sku, tier, symbol, *_ = _ELIB[part['catalog_id']]
        fp, row = footprint(sku), records[sku]
        _need(row['lcsc_id'] == sku == part['sku'] and row['jlcpcb_class'] == tier and row['symbol_uuid'] == symbol
              and row['footprint_uuid'] == fp['uuid'] and row['footprint_sha256'] == fp['sha256']
              and row['pins'] == _roles(sku) and row['pad_counts'] == Counter(p[0] for p in fp['pads']),
              f'{sku}: elib and physical catalog disagree')
    current = None
    if DEFAULT_ELIB.is_file():
        _need(checked_bom(parts) == records, 'live elib records differ from fitted BOM')
        digest = sha256()
        with DEFAULT_ELIB.open('rb') as source:
            while block := source.read(1024 * 1024):
                digest.update(block)
        current = digest.hexdigest()
    return dict(ok=True, skus=len(records), recorded_sha256=library['sha256'], current_sha256=current)


def _wireless(report, proofs):
    excluded = {'C8963', 'C22787', 'C7377', 'C128989'}
    _need(report['exclusions']['skus'] == dict.fromkeys(excluded, 0), 'T2 wired or CT firmware residue')
    for zone in report['boards']:
        proof = proofs['boards']['boards']['t2_wireless/' + zone]
        _need(not excluded.intersection(proof['manufacturing']['skus']), f'{zone}: T2 excluded hardware')
        binding = report['bindings'][zone]
        _need(binding['masks'].keys() == {'RADIO_PEERS'}, f'{zone}: T2 must use ESP-NOW only')


def _replay(root, names, *, delivery):
    _need({p.name for p in (root / 'native').iterdir()} == {p.name for p in (root / 'evidence').iterdir()}
          == set(names), 'missing or unclaimed native projects')
    reports = {name: _read(root / 'evidence' / name / 'project.json') for name in names}
    result = {section: dict(ok=True, boards={}) for section in _SECTIONS}
    result['sessions'] = session_proof(reports)
    libraries = result['parity']['library'] = {}
    firmware = result['physics']['firmware'] = {}
    families = native_families() if delivery else {}
    for name, project in reports.items():
        folder = root / 'evidence' / name
        ir = _read(folder / 'family.json')
        available = validate_family(ir)
        documents = verify_project(root / 'native' / name, project)
        _need(documents.keys() <= set(available), f'{name}: unknown board selection')
        if delivery:
            topology, zones = _PROJECTS[name]
            _need(project['zones'] == zones and _matches(ir, families[topology].to_dict()), f'{name}: M1 solution drift')
        expected = {'project.json', 'family.json'} | {f'{z}/{file}' for z in documents for file in _EXPORTS}
        _need(_inventory(folder) == expected, f'{name}: missing or unclaimed evidence')
        parts = {zone: board_parts(ir, zone) for zone in documents}
        fitted = {(z, ref): part for z, rows in parts.items() for ref, part in rows.items()}
        libraries[name] = _library(fitted, project['library'])
        with TemporaryDirectory(prefix='m3-firmware-', dir=TMP if os.name == 'nt' else None) as work:
            firmware[name] = fitted_firmware(ir, Path(work) / 'generated')
        plans = {board['board_id']: board for board in ir['boards']}
        for zone, (sheet, pcb) in documents.items():
            key = name + '/' + zone
            evidence = folder / zone
            data = _read(evidence / 'board.json')
            rows = parts[zone]
            sch, parity = verify_import(sheet, pcb, rows, project['library']['parts'], data)
            sch['images'] = verify_images(evidence, data['cold']['images'])
            route, board = verify_route(evidence, pcb, rows, data)
            board['silk'] = verify_silk(pcb, data['pcb']['silk'])
            board['strict_documents'] = len(project['format'])
            board['project_sha256'] = project['project_sha256']
            parity['channels'] = route['channels']
            physics = verify_physics(pcb, rows, plans[zone])
            for section, proof in zip(_SECTIONS, (sch, parity, route, board, physics)):
                _need(proof['ok'] is True, f'{key}: {section} failed')
                result[section]['boards'][key] = proof
        if delivery and name == 't2_wireless':
            _wireless(firmware[name], result)
    if delivery:
        corpus = _read(root / 'routability-benchmark.json')
        _need(verify_benchmark(corpus), 'invalid or incomplete routability benchmark')
        result['routing']['benchmark'] = {k: corpus[k] for k in ('total', 'first_pass', 'final_pass', 'first_rate', 'final_rate')}
        measurements = result['physics']['boards']
        expected = {'t1_bedside/bedside': {'input_protection', 'ups', 'oring', 'eolr'},
                    't2_wireless/bedside': {'input_protection', 'ups', 'oring', 'eolr'},
                    't2_wireless/bathroom': {'battery', 'radar', 'water'},
                    't4_kitchen/kitchen': {'input_protection', 'oring', 'water', 'ct'}}
        _need(measurements.keys() == expected.keys() and all(keys <= measurements[k].keys() for k, keys in expected.items()),
              'incomplete native physical experiments')
    return dict(ok=True, **result)


def verify_build(root: Path, name: str) -> dict:
    """Recheck a single compiler output, including any selected subset of its boards."""
    return _replay(root, [name], delivery=False)


def verify_archive(root: Path) -> dict:
    """Qualify the complete 042 delivery from the same portable inputs used in CI."""
    try:
        return _replay(Path(root), _PROJECTS, delivery=True)
    except (OSError, KeyError, TypeError, AttributeError, IndexError, ArithmeticError) as exc:
        raise ValueError(f'incomplete or malformed native archive: {exc}') from exc
