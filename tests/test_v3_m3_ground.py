"""Saved two-layer ground regressions, including cuts in a reduced R6 board."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from eda_adapter.v3.gnd_continuity import audit_ground
from wish2care.v3.native import _documents, board_from_documents

_BOARDS = Path(__file__).resolve().parents[1] / 'designs/staging/care_mesh_pro_v2/pcb'


@pytest.mark.parametrize('number,pads,lower', [(1, 50, 6.099300), (2, 26, 6.099300), (3, 37, 6.036975)])
def test_archived_ground_including_plated_usb_lands(number, pads, lower):
    report = audit_ground(_BOARDS / f'PCB{number}.epcb2')
    assert report['pads'] == pads
    assert report['ok'] and report['components'] == 1 and not report['floating_islands'], report
    assert report['min_clearance_mil'] == pytest.approx(lower, abs=1e-6)
    assert json.loads(json.dumps(report, allow_nan=False)) == report


def _rectangle(x1, y1, x2, y2):
    return [x1, y1, 'L', x1, y2, x2, y2, x2, y1, x1, y1]


def _via(x, y):
    return dict(centerX=x, centerY=y, netName='GND', holeDiameter=12, viaDiameter=24, viaType='NORMAL')


@pytest.fixture(scope='module')
def reduced():
    # Retain the actual 0603 footprint, device and placement transforms. Rewire
    # the inner two pads to GND and the outer two to VBUS_PROT for these cuts.
    source = _documents(_BOARDS / 'PCB1.epcb2')
    board = board_from_documents(source)
    parts = [board.components[r] for r in ('R5', 'R6')]
    ids = {p['id'] for p in parts}
    docs = {(kind, p[key]): source[kind, p[key]] for p in parts
            for kind, key in [('FOOTPRINT', 'footprint_uuid'), ('DEVICE', 'device_uuid')]}
    rows = source['PCB', board.pcb_uuid]
    pcb = {kind: rows[kind] for kind in ('META', 'NET', 'POUR')}
    pcb['COMPONENT'] = {k: v for k, v in rows['COMPONENT'].items() if k in ids}
    pcb['ATTR'] = {k: v for k, v in rows['ATTR'].items() if v['parentId'] in ids}
    pcb['PAD_NET'] = {k: dict(v, padNet='GND' if v['padNet'] == 'VBUS_SENSE_ADC' else 'VBUS_PROT')
                      for k, v in rows['PAD_NET'].items() if json.loads(k)[1] in ids}
    pcb['POLY'] = {'edge': dict(layerId=11, polyType='NORMAL', path=_rectangle(800, 800, 1300, 1200))}
    pcb['VIA'] = {'bridge': _via(1060, 1020)}
    pcb['POURED'] = {}
    for uid, pour in pcb['POUR'].items():
        pour['path'] = [_rectangle(970, 940, 1130, 1090)]
        item = dict(fill=True, strokeWidth=0, path=[_rectangle(98, 95, 112.8, 108)])
        pcb['POURED'][json.dumps(['POURED', uid])] = dict(pourFill=[item])
    docs['PCB', board.pcb_uuid] = pcb
    return docs


@pytest.fixture
def docs(reduced):
    return deepcopy(reduced)


@pytest.fixture
def sample(tmp_path, docs):
    pcb = next(rows for (kind, _), rows in docs.items() if kind == 'PCB')
    top = next(uid for uid, row in pcb['POUR'].items() if row['layerId'] == 1)
    items = pcb['POURED'][json.dumps(['POURED', top])]['pourFill']

    def audit():
        path = tmp_path / 'cut.epcb2'
        with path.open('w', encoding='utf-8') as out:
            for (kind, uid), rows in docs.items():
                head = json.dumps(dict(docType=kind, uuid=uid))
                out.write('{"type":"DOCHEAD"}||' + head + '|\n')
                for ty, entries in rows.items():
                    for key, value in entries.items():
                        header = json.dumps(dict(type=ty, id=key, ticket=1))
                        out.write(header + '||' + json.dumps(value) + '|\n')
        return audit_ground(path)

    return pcb, items, audit


def test_solved_aperture_and_thermal_cut(sample):
    pcb, items, audit = sample
    # The original POUR still encloses both pads. The solved hole excludes R5.
    items[0]['path'].append([98.2, 98.8, 'L', 102.4, 98.8, 102.4, 104, 98.2, 104, 98.2, 98.8])
    report = audit()
    assert not report['ok'] and report['components'] == 2
    items.append(dict(fill=False, strokeWidth=1, path=[[100.206, 101.18, 'L', 104, 101.18]]))
    assert audit()['ok']
    items.pop()
    pcb['LINE'] = {'bridge': dict(layerId=2, netName='GND', startX=1002.06, startY=1011.8,
                                 endX=1040, endY=1011.8, width=10)}
    assert audit()['components'] == 2
    pcb['LINE']['bridge']['layerId'] = 1
    assert audit()['ok']


def test_unstitched_bottom_island_and_repair(sample):
    pcb, _, audit = sample
    del pcb['VIA']['bridge']
    broken = audit()
    assert not broken['ok'] and broken['components'] == 1 and broken['floating_islands'] == 1
    (center,) = broken['stitch_candidates']
    assert all(round(n, 1) == n for n in center)
    pcb['VIA']['stitch'] = _via(*center)
    assert audit()['ok']
    del pcb['VIA']['stitch']
    pcb['REGION'] = {'rf': dict(regionType='PROHIBIT', layerId=1, locked=True,
                                prohibitType=['VIA'], path=[_rectangle(970, 940, 1130, 1090)])}
    assert not audit()['stitch_candidates']


def test_plated_slot_is_the_only_layer_bridge(sample, docs):
    pcb, _, audit = sample
    pcb['VIA'].clear()
    footprint = next(rows for (kind, _), rows in docs.items() if kind == 'FOOTPRINT')
    # The USB shell slot dimensions, placed at the existing pair of pin-2 lands.
    land = footprint['PAD']['e12']
    land.update(layerId=12, plated=True, relativeAngle=90, padOffsetX=0,
                hole=dict(holeType='SLOT', width=55.1, height=27.6),
                defaultPad=dict(padType='OVAL', width=47.2, height=70.9))
    assert audit()['ok']
    land['plated'] = False
    with pytest.raises(ValueError):
        audit()


def test_unequal_net_gap_includes_both_nc_lands_and_trace_width(sample):
    pcb, _, audit = sample
    for pad in pcb['PAD_NET'].values():
        if pad['padNet'] == 'VBUS_PROT':
            pad['padNet'] = ''
    # The left NC pad starts at 942.74 - 31.751/2. The 10 mil trace ends
    # exactly six mil to its left.
    trace = dict(layerId=1, netName='3V3', startX=915.8645, startY=1000,
                 endX=915.8645, endY=1020, width=10)
    pcb['LINE'] = {'foreign': trace}
    legal = audit()
    assert legal['ok'] and legal['min_clearance_mil'] == 6.0
    trace['width'] += 0.002
    failed = audit()
    assert not failed['ok'] and failed['min_clearance_mil'] == pytest.approx(5.999)


def test_unplated_mounting_hole_remains_an_obstacle_on_both_faces(sample):
    pcb, _, audit = sample
    # Approach the shared south pour edge at y=950, clear of the top-side resistors.
    hole = dict(layerId=12, centerX=1050, centerY=870, plated=False, netName='',
                specialPad=[], padOffsetX=0, padOffsetY=0,
                hole=dict(holeType='ROUND', width=126, height=126),
                defaultPad=dict(padType='ELLIPSE', width=126, height=126))
    pcb['PAD'] = {'mount': hole}
    assert audit()['ok']
    hole['centerY'] = 880
    failed = audit()
    assert not failed['ok']
    for face in ('1', '2'):
        assert failed['layers'][face]['min_clearance_mil'] == pytest.approx(2.9996)
        assert ['mount', ''] in failed['layers'][face]['closest']
    hole['plated'] = True
    with pytest.raises(ValueError, match='unsupported board copper'):
        audit()


def test_foreign_via_against_solved_fill_and_missing_result(sample):
    pcb, _, audit = sample
    pcb['VIA']['foreign'] = dict(_via(1060, 1102), netName='3V3')
    report = audit()
    assert not report['ok'] and report['min_clearance_mil'] == pytest.approx(5.9996)
    pcb['VIA']['foreign']['centerY'] += 0.1
    assert audit()['ok']
    pcb['POURED'].popitem()
    with pytest.raises(ValueError, match='POURED'):
        audit()
