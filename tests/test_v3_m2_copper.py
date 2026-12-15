"""Regression cases for physical paths that a PAD_NET join cannot distinguish."""
from dataclasses import replace

import pytest

from wish2care.v3.copper import extract_copper
from wish2care.v3.mutations import STAGE
from wish2care.v3.native import _documents, board_from_documents


@pytest.mark.parametrize('number', [1, 2, 3])
def test_all_routed_pads_reach_their_stars(number):
    path = STAGE / 'pcb' / f'PCB{number}.epcb2'
    docs = _documents(path)
    board = board_from_documents(docs)
    rows = extract_copper(docs, board)
    assert len(rows) == len(board.pad_net_records)
    assert all(r['ohm'] is None for r in rows if not r['net'])
    routed = [r for r in rows if r['net']]
    assert not [r for r in routed if r['ohm'] is None or not 0 < r['ohm'] < 1]
    assert any(r['pour'] for r in routed if r['net'] == 'GND')
    assert any(r['vias'] and r['length_mm'] > 1 for r in routed if r['net'] == '3V3')
    if number in (1, 3):
        lands = [r for r in rows if (r['ref'], r['pin']) == ('J1', '0')]
        assert len({(r['x_mm'], r['y_mm']) for r in lands}) == 4


def test_actual_sense_trace_cut_preserves_divider():
    path = STAGE / 'pcb' / 'PCB1.epcb2'
    docs = _documents(path)
    board = board_from_documents(docs)
    net = 'VBUS_SENSE_ADC'
    records = {k: r for k, r in board.pad_net_records.items() if r['net'] == net}
    lines = [t for t in board.tracks if t['netName'] == net]
    vias = [v for v in board.vias if v['netName'] == net]
    longest = max(lines, key=lambda t: (t['endX'] - t['startX'])**2 + (t['endY'] - t['startY'])**2)
    broken = replace(board, pad_net_records=records, tracks=[t for t in lines if t != longest],
                     vias=vias, pours=[])
    rows = {r['ref']: r for r in extract_copper(docs, broken)}
    assert rows['U3']['net'] == net and rows['U3']['ohm'] is None
    assert rows['R5']['ohm'] > 0 and rows['R6']['ohm'] > 0
    assert rows['R5']['length_mm'] + rows['R6']['length_mm'] == pytest.approx(102.1 * .0254)


@pytest.fixture(scope='module')
def divider():
    # Use the measured R5.2 and R6.1 lands, 102.18 mil apart. Isolate them
    # from all other copper to exercise single, analytically solvable paths.
    path = STAGE / 'pcb' / 'PCB1.epcb2'
    docs = _documents(path)
    board = board_from_documents(docs)
    pads = {k: v for k, v in board.pad_net_records.items()
            if v['net'] == 'VBUS_SENSE_ADC' and v['ref'] in ('R5', 'R6')}
    return docs, replace(board, pad_net_records=pads, tracks=[], vias=[], pours=[])


def _line(start, end, layer=1, width=10):
    return dict(layerId=layer, startX=start, startY=1011.8, endX=end, endY=1011.8,
                width=width, netName='VBUS_SENSE_ADC')


def test_width_change_vias_and_cut(divider):
    docs, board = divider
    tracks = [_line(1002.06, 1030), _line(1030, 1070, 2, 20), _line(1070, 1104.24)]
    vias = [dict(centerX=x, centerY=1011.8, viaDiameter=24, holeDiameter=12,
                 netName='VBUS_SENSE_ADC') for x in (1030, 1070)]
    rows = extract_copper(docs, replace(board, tracks=tracks, vias=vias))
    assert sum(r['length_mm'] for r in rows) == pytest.approx(102.18 * .0254)
    assert sum(r['vias'] for r in rows) == 2
    expected = 1.724e-8 / 35e-6 * (62.18/10 + 40/20) + .002
    assert [r['ohm'] for r in rows] == pytest.approx([expected/2, expected/2])
    for cut in (replace(board, tracks=tracks, vias=vias[1:]),
                replace(board, tracks=tracks[::2], vias=vias)):
        assert all(r['ohm'] is None for r in extract_copper(docs, cut))


def test_solved_pour_hole_and_thermal_cut(divider):
    docs, board = divider
    # The retained POUR envelope encloses both pads. The solved POURED has
    # an aperture around the left pad, bridged only by one thermal spoke.
    body = dict(fill=True, strokeWidth=0, path=[
        [95, 96, 'L', 95, 106, 115, 106, 115, 96, 95, 96],
        [97, 98, 'L', 103, 98, 103, 104, 97, 104, 97, 98]])
    spoke = dict(fill=False, strokeWidth=1, path=[[100.206, 101.18, 'L', 104, 101.18]])
    pour = dict(layer=1, net='VBUS_SENSE_ADC', pour_fill=[body, spoke])
    left, right = extract_copper(docs, replace(board, pours=[pour]))
    assert left['pour'] and right['pour']
    assert left['ohm'] > right['ohm'] == pytest.approx(.0005)
    assert left['length_mm'] > 0
    # Even copper under each pad cannot bridge two disjoint polygons.
    island = dict(fill=True, strokeWidth=0, path=[
        [98, 99, 'L', 98, 103, 102, 103, 102, 99, 98, 99]])
    for broken in (dict(pour, pour_fill=[body]), dict(pour, layer=2),
                   dict(pour, pour_fill=[body, island])):
        assert all(r['ohm'] is None for r in extract_copper(docs, replace(board, pours=[broken])))


def test_junction_and_geometric_star_are_independent_of_ids(divider):
    docs, board = divider
    horizontal = _line(980, 1104.24)
    # A T contact in the middle of the horizontal trace reaches a shifted pad.
    branch = dict(_line(1002.06, 1002.06), endY=1111.8)
    parts = dict(board.components)
    parts['R5'] = dict(parts['R5'], y_mm=1111.8 * .0254)
    routed = replace(board, components=parts, tracks=[horizontal, branch])
    before = extract_copper(docs, routed)
    assert sum(r['length_mm'] for r in before) == pytest.approx(202.18 * .0254)
    renamed = {ref + 'x': dict(p, ref=ref + 'x', id=ref + 'new') for ref, p in parts.items()}
    records = {str(i): dict(r, ref=r['ref'] + 'x', component_id=r['ref'] + 'new')
               for i, r in enumerate(reversed(board.pad_net_records.values()))}
    after = extract_copper(docs, replace(routed, components=renamed, pad_net_records=records,
                                         tracks=[dict(branch, id='b'), dict(horizontal, id='a')]))
    assert after == [dict(r, ref=r['ref'] + 'x') for r in before]
