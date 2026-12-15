"""Exercise offline M3 project checks on the two real 039 qualification boards."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import shutil

import pytest

from eda_adapter.v3.project_proof import verify_project


_SOURCE = Path(__file__).resolve().parents[1] / 'artifacts/v3/039-m0-m1-foundation-and-synthesis'


@pytest.fixture
def project(tmp_path):
    receipt = json.loads((_SOURCE / 'cad-qualification-r1.json').read_bytes())
    folder = tmp_path / Path(receipt['bundle']['project']).stem
    shutil.copytree(_SOURCE / 'native', folder)
    # 039 recorded the empty descriptor digest separately and compared the
    # cold tree in memory. Supply both in the M3 receipt shape.
    report = {k: receipt[k] for k in ('bundle', 'tree', 'format', 'project_sha256')}
    report['bootstrap'] = dict(saved=receipt['bootstrap']['saved'], sha256=receipt['blank_sha256'])
    report['cold_tree'] = deepcopy(report['tree'])
    report['zones'] = ['west', 'east']
    return folder, report


def test_same_page_title_resolves_to_distinct_boards_in_zone_order(project):
    folder, report = project
    pairs = verify_project(folder, report)
    assert list(pairs.items()) == [
        ('west', (folder / 'sch/Schematic1/P1.esch2', folder / 'pcb/PCB1.epcb2')),
        ('east', (folder / 'sch/Schematic2/P1.esch2', folder / 'pcb/PCB2.epcb2')),
    ]


@pytest.mark.parametrize('key', ['sch', 'page', 'pcb'])
def test_matching_warm_and_cold_trees_cannot_swap_documents(project, key):
    folder, report = project
    for tree in (report['tree'], report['cold_tree']):
        first, second = tree['boards']
        first[key], second[key] = second[key], first[key]
    with pytest.raises(ValueError, match='UUID association'):
        verify_project(folder, report)


def test_cold_tree_must_be_same_project(project):
    folder, report = project
    report['cold_tree']['uuid'] = '1' * 64
    with pytest.raises(ValueError, match='cold project tree'):
        verify_project(folder, report)


@pytest.mark.parametrize('zones', [['west', 'west'], ['west'], ['west', '../east']])
def test_zones_cannot_overwrite_or_escape(project, zones):
    folder, report = project
    report['zones'] = zones
    with pytest.raises(ValueError, match='zones'):
        verify_project(folder, report)


def test_tree_must_cover_every_registered_board(project):
    folder, report = project
    report['tree']['boards'].pop()
    report['cold_tree']['boards'].pop()
    report['zones'].pop()
    with pytest.raises(ValueError, match='boards registry'):
        verify_project(folder, report)


def test_rehashed_descriptor_cannot_invent_an_unclaimed_board(project):
    folder, report = project
    path = folder / report['bundle']['project']
    doc = json.loads(path.read_bytes())
    ident = 'a' * 16
    doc['profile']['boards'][ident] = dict(uuid=ident, title='Board3', zIndex=3)
    raw = json.dumps(doc).encode()
    path.write_bytes(raw)
    report['project_sha256'] = sha256(raw).hexdigest()
    with pytest.raises(ValueError, match='boards registry'):
        verify_project(folder, report)


@pytest.mark.parametrize('relative', ['pcb/PCB1.epcb2', 'sch/Schematic1/Schematic1.ecfg', 'panel/Panel1.epan2', None])
def test_digest_catches_byte_drift_even_when_registry_unchanged(project, relative):
    folder, report = project
    with (folder / (relative or report['bundle']['project'])).open('ab') as target:
        target.write(b'\n')
    with pytest.raises(ValueError, match='SHA-256'):
        verify_project(folder, report)


def test_bootstrap_digest_bound_to_this_empty_project(project):
    folder, report = project
    report['bootstrap']['sha256'] = report['project_sha256']
    with pytest.raises(ValueError, match='bootstrap'):
        verify_project(folder, report)


def test_misnamed_project_even_with_matching_bundle(project):
    folder, report = project
    (folder / report['bundle']['project']).rename(folder / 'other.eprj3')
    report['bundle']['project'] = 'other.eprj3'
    with pytest.raises(ValueError, match='filename'):
        verify_project(folder, report)


def test_bundle_must_match_disk(project):
    folder, report = project
    report['bundle']['files'][0]['uuid'] = 'b' * 16
    with pytest.raises(ValueError, match='bundle'):
        verify_project(folder, report)


def test_unclaimed_file_even_with_format_receipt(project):
    folder, report = project
    name = 'sch/Schematic1/P1.esch2'
    shutil.copyfile(folder / name, folder / (name + '.bak'))
    report['format'][name + '.bak'] = report['format'][name]
    with pytest.raises(ValueError, match='coverage'):
        verify_project(folder, report)


def test_panel_needs_format_evidence(project):
    folder, report = project
    del report['format']['panel/Panel1.epan2']
    with pytest.raises(ValueError, match='coverage'):
        verify_project(folder, report)


@pytest.mark.parametrize('severity, count', [('error', 1), ('warning', 1), ('error', False)])
def test_strict_counts_must_be_integer_zeros(project, severity, count):
    folder, report = project
    strict = report['format']['pcb/PCB2.epcb2']['strict']
    strict[severity] = count
    if count:
        strict['byCode']['SCHEMA_REQUIRED'] = count
    with pytest.raises(ValueError, match='strict format'):
        verify_project(folder, report)
