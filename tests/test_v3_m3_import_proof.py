"""Offline replay and corruption checks against the saved T1 bedside import."""
import json
from pathlib import Path

import pytest

from eda_adapter.v3.import_proof import verify_import
from eda_adapter.v3.netlist import board_parts


_ARCHIVE = Path(__file__).resolve().parents[1] / 'artifacts/v3/043-m3-native-macro-cad'


@pytest.fixture
def bedside():
    evidence = _ARCHIVE / 'evidence/t1_bedside'
    native = _ARCHIVE / 'native/t1_bedside'
    sheet, = native.glob('sch/*/*.esch2')
    pcb, = native.glob('pcb/*.epcb2')
    family = json.loads((evidence / 'family.json').read_bytes())
    project = json.loads((evidence / 'project.json').read_bytes())
    report = json.loads((evidence / 'bedside/board.json').read_bytes())
    return sheet, pcb, board_parts(family, 'bedside'), project['library']['parts'], report


def test_import_replays_unplaced_origins_and_counts_physical_contacts(bedside):
    _, _, parts, devices, report = bedside
    report['initial']['J1']['pads'].reverse()
    # The warm renderer can report a signed, sub-ulp rotation for a saved 270° pose.
    part = next(p for p in report['pcb']['dom'].values() if round(p['angle']) % 360 == 270)
    part['angle'] = -90.00000000000001
    report['cold']['sch_parts']['J1']['pins'].reverse()
    schematic, pcb = verify_import(*bedside)
    pads = sum(sum(devices[p['sku']]['pad_counts'].values()) for p in parts.values())
    assert schematic['ok'] is pcb['ok'] is True
    assert schematic['parts'] == pcb['imported'] == pcb['components'] == len(parts)
    assert schematic['pins'] == pcb['pads'] == pads
    assert schematic['nc'] == pcb['nc'] == sum(not net for p in parts.values() for net in p['pins'].values())
    assert pcb['nets'] == len({net for p in parts.values() for net in p['pins'].values() if net})


@pytest.mark.parametrize('field', ['imported', 'saved', 'count'])
def test_import_must_be_complete_and_saved(bedside, field):
    receipt = bedside[-1]['imported']
    receipt[field] = receipt[field] - 1 if field == 'count' else False
    with pytest.raises(ValueError, match='import or save'):
        verify_import(*bedside)


def test_pending_document_invalidates_successful_import(bedside):
    bedside[-1]['imported']['persist']['value']['pendingDocs'].append('PCB1')
    with pytest.raises(ValueError, match='persistence'):
        verify_import(*bedside)


def test_import_summary_must_reconcile_with_physical_pads(bedside):
    bedside[-1]['initial_parity']['pads'] -= 1
    with pytest.raises(ValueError, match='initial parity summary'):
        verify_import(*bedside)


@pytest.mark.parametrize('field', ['id', 'uid', 'sku', 'footprint'])
def test_first_import_cannot_borrow_another_components_identity(bedside, field):
    initial = bedside[-1]['initial']
    initial['J1'][field] = initial['R1'][field]
    with pytest.raises(ValueError, match='initial PCB identity'):
        verify_import(*bedside)


def test_initial_rotation_must_precede_macro_placement(bedside):
    bedside[-1]['initial']['J1']['angle'] = 90
    with pytest.raises(ValueError, match='initial rotation'):
        verify_import(*bedside)


def test_cold_pcb_rotation_drift_is_not_a_wraparound(bedside):
    bedside[-1]['cold']['dom']['J1']['angle'] += .01
    with pytest.raises(ValueError, match='PCB placement'):
        verify_import(*bedside)


def test_initial_origin_must_explain_all_pad_centers(bedside):
    bedside[-1]['initial']['J1']['x'] += 1
    with pytest.raises(ValueError, match='displaced DOM pad'):
        verify_import(*bedside)


def test_repeated_shell_pad_cannot_replace_another_at_first_import(bedside):
    shells = [p for p in bedside[-1]['initial']['J1']['pads'] if p['n'] == '0']
    shells[0].update(shells[1])
    with pytest.raises(ValueError, match='duplicate or displaced'):
        verify_import(*bedside)


@pytest.mark.parametrize('stage', ['initial', 'pcb', 'cold'])
def test_every_readback_must_keep_unused_usb_contacts_disconnected(bedside, stage):
    report = bedside[-1]
    dom = report['initial'] if stage == 'initial' else report[stage]['dom']
    next(p for p in dom['J1']['pads'] if p['n'] == 'A6')['net'] = 'GND'
    with pytest.raises(ValueError, match='DOM pad net'):
        verify_import(*bedside)


def test_cold_schematic_cannot_lose_nc(bedside):
    pins = bedside[-1]['cold']['sch_parts']['J1']['pins']
    next(pin for pin in pins if pin[0] == 'A6')[3] = False
    with pytest.raises(ValueError, match='cold schematic'):
        verify_import(*bedside)


def test_matching_schematic_readbacks_must_still_agree_with_sheet(bedside):
    report = bedside[-1]
    for readback in (report['sch']['parts'], report['cold']['sch_parts']):
        readback['J1']['pins'][0][1] += 5
    with pytest.raises(ValueError, match='disk/runtime pins'):
        verify_import(*bedside)


def test_import_must_resolve_the_audited_device_even_with_agreeing_doms(bedside):
    bedside[3][bedside[2]['J1']['sku']]['device_uuid'] = '0' * 32
    with pytest.raises(ValueError, match='source UUID'):
        verify_import(*bedside)


@pytest.mark.parametrize('stage', ['warm', 'cold'])
@pytest.mark.parametrize('change', [dict(strict=1), dict(stable=False), dict(findings=['warning'])])
def test_schematic_drc_must_be_stable_strict_and_empty(bedside, stage, change):
    report = bedside[-1]
    (report if stage == 'warm' else report['cold'])['sch_drc'].update(change)
    with pytest.raises(ValueError, match=stage + ' schematic DRC'):
        verify_import(*bedside)


@pytest.mark.parametrize('stage', ['pcb', 'cold'])
@pytest.mark.parametrize('change', [dict(strict=False), dict(drc=['warning']), dict(rats={'total': 1}),
                                    dict(rats={'total': 0, 'items': ['open'], 'hasMore': False})])
def test_pcb_drc_and_ratlines_must_be_clear(bedside, stage, change):
    bedside[-1][stage]['drc'].update(change)
    with pytest.raises(ValueError, match='PCB DRC or ratlines'):
        verify_import(*bedside)
