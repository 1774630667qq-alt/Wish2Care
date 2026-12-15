"""Offline saved-board mutations, with independent DSN/SES and native geometry."""
import json
from math import cos, pi, sin

import pytest

from eda_adapter.v3.board_proof import verify_board


_DSN = '''(PCB "coupon" (resolution mil 1000) (structure (via via0))
 (placement (component u1 (place u1 0 0 front 0)))
 (library (image u1 (pin shell 1 500 600) (pin shell 2 800 600) (pin smd 3 635 640.13)
                    (pin post 4 612.4 426.2)
                    (pin slot 5 753.7 369.9) (pin slot 6 753.7 710.1)
                    (pin slot 7 588.4 710.1) (pin slot 8 588.4 369.9))
  (padstack slot (shape (rect TopLayer -35 -23 35 23)) (shape (rect BottomLayer -35 -23 35 23)))
  (padstack post (shape (circle TopLayer 29.6 0 0)) (shape (circle BottomLayer 29.6 0 0)))
  (padstack shell (shape (circle TopLayer 28)) (shape (circle BottomLayer 28)))
  (padstack smd (shape (circle TopLayer 12))))
 (network (net GND (pins u1-1 u1-2 u1-5 u1-6 u1-7 u1-8))))'''
_SES = '''(session coupon (base_design coupon) (routes (resolution mil 1000)
 (library_out (padstack via0 (shape (circle TopLayer 24000)) (shape (circle BottomLayer 24000))))
 (network_out (net GND
  (wire (path TopLayer 10000 500000 600000 550000 600000 700000 600000 750000 650000))
  (via via0 750000 650000)
  (wire (path BottomLayer 10000 750000 650000 800000 600000))))))'''


def _line(layer, x, y, u, v):
    return dict(layerId=layer, netName='GND', width=10, startX=x, startY=y, endX=u, endY=v)


def _hole_guard(x, y):
    radius = 197.1 / cos(pi/32)
    points = [(round(x + radius*cos(i*pi/16), 1), round(y + radius*sin(i*pi/16), 1))
              for i in range(32, -1, -1)]
    return dict(layerId=12, regionType='PROHIBIT', prohibitType=['TRACK', 'COMPONENT', 'COPPER', 'FILL'],
                path=[[*points[0], 'L', *(a for vertex in points[1:] for a in vertex)]])


@pytest.fixture
def coupon(tmp_path):
    pcb, dsn, ses = (tmp_path / name for name in ('coupon.epcb2', 'export.dsn', 'projected.ses'))
    dsn.write_text(_DSN, encoding='utf-8')
    ses.write_text(_SES, encoding='utf-8')
    holes = [[200, 200], [1300, 200], [200, 1000], [1300, 1000]]
    layout = dict(width=1500, height=1200, holes=holes, hole_keepout_radius=197,
                  keepouts=[[1300, 520, 1500, 650]], placements={'J1': dict(x=650, y=540, angle=90)})
    # The four C167321 shield slots share a number. Only land c is NC.
    pads = {'a': dict(num='2', centerX=60, centerY=150, layerId=1, hole=None),
            'b': dict(num='2', centerX=60, centerY=-150, layerId=1, hole=None),
            'c': dict(num='1', centerX=100.125, centerY=15, layerId=1, hole=None)}
    for i, (x, y) in enumerate([(-170.1, -103.7), (170.1, -103.7), (170.1, 61.6), (-170.1, 61.6)]):
        pads[f'slot{i}'] = dict(num='0', centerX=x, centerY=y, layerId=12, padAngle=0, relativeAngle=90,
                                plated=True, specialPad=[], padOffsetX=0, padOffsetY=0,
                                hole=dict(holeType='SLOT', width=55.1 if i < 2 else 63, height=27.6),
                                defaultPad=dict(padType='OVAL', width=47.2 if i < 2 else 43.3,
                                                height=70.9 if i < 2 else 78.7))
    fills = {'post': dict(layerId=12, netName='', fillStyle='SOLID', path=[['CIRCLE', -113.8, 37.6, 14.8]])}
    device = {'META': {'META': dict(attributes={'Supplier Part': 'C167321', 'Footprint': 'fp'})}}
    matrix = [[10 if 7 in (i, j) else 6 for j in range(n)] for i, n in enumerate((*range(1, 12), 11, 12))]
    rule = dict(ruleState='DEFAULT', ruleContext=dict(isForAll='ALL', unit='mm',
                safeSpacing=[dict(layerId=1, isOpen=True, content=matrix)]))
    rows = {
        'CANVAS': {'CANVAS': dict(originX=0, originY=0)},
        'RULE': {json.dumps(['RULE', 'SAFE', 'copperThickness1oz']): rule},
        'COMPONENT': {'j': dict(x=650, y=540, angle=90, layerId=1, attrs={'Device': 'device'},
                                pinSwapInfo={'j'+key: {} for key in pads})},
        'ATTR': {'ref': dict(parentId='j', key='Designator', value='J1')},
        'NET': {json.dumps(['NET', 'GND']): {}},
        'PAD_NET': {json.dumps(['PAD_NET', 'j', p['num'], key]): dict(padNet='GND' if key != 'c' else '')
                    for key, p in pads.items()},
        'POLY': {'outline': dict(layerId=11, polyType='NORMAL', path=[0, 0, 'L', 1500, 0, 1500, 1200, 0, 1200, 0, 0])},
        'PAD': {str(i): dict(centerX=x, centerY=y, layerId=12, netName='', num='', plated=False,
                             hole=dict(holeType='ROUND', width=126, height=126), specialPad=[],
                             defaultPad=dict(padType='ELLIPSE', width=126, height=126), padOffsetX=0, padOffsetY=0)
                for i, (x, y) in enumerate(holes)},
        'REGION': {str(i): _hole_guard(x, y) for i, (x, y) in enumerate(holes)},
        'LINE': {'a': _line(1, 700, 600, 500, 600), 'b': _line(1, 750, 650, 700, 600),
                 'c': _line(2, 800, 600, 780, 620), 'd': _line(2, 780, 620, 750, 650)},
        'VIA': {k: dict(centerX=x, centerY=y, netName='GND', viaType='NORMAL', viaDiameter=24, holeDiameter=12)
                for k, x, y in [('route', 750, 650), ('stitch', 720, 500)]},
    }
    rows['REGION']['rf'] = dict(layerId=12, regionType='PROHIBIT', prohibitType=['TRACK', 'COPPER', 'FILL'],
                                path=[[1300, 520, 'L', 1300, 650, 1500, 650, 1500, 520, 1300, 520]])

    def audit(trims=(), *, slot_change=None):
        if slot_change:
            pads['slot0'].update(slot_change)
        with pcb.open('w', encoding='utf-8') as f:
            for kind, uid, doc in [('FOOTPRINT', 'fp', {'PAD': pads, 'FILL': fills}),
                                   ('DEVICE', 'device', device), ('PCB', 'b', rows)]:
                f.write('{"type":"DOCHEAD"}||' + json.dumps(dict(docType=kind, uuid=uid)) + '|\n')
                for ty, entries in doc.items():
                    for key, value in entries.items():
                        f.write(json.dumps(dict(type=ty, id=key, ticket=1)) + '||' + json.dumps(value) + '|\n')
        return verify_board(pcb, layout, dsn, ses, [{'x': 720, 'y': 500}], list(trims))

    return rows, dsn, matrix, audit


def test_merged_top_and_split_bottom_with_reversed_runs_and_explicit_stitch(coupon):
    rows, _, _, audit = coupon
    result = audit()
    assert result['ok'] and result['dsn_pads'] == 7 and result['dsn_holes'] == 1
    assert result['ses_vias'] == 1 and result['vias'] == 2
    # A coincident segment hides in a set union but changes total projected copper.
    rows['LINE']['duplicate'] = rows['LINE']['a']
    with pytest.raises(ValueError, match='copper lines'):
        audit()


@pytest.mark.parametrize('kind,key,change', [
    ('CANVAS', 'CANVAS', dict(originY=1200)),
    ('POLY', 'outline', dict(path=[0, 0, 'L', 1500, 0, 1500, -1200, 0, -1200, 0, 0])),
    ('PAD', '0', dict(plated=True)), ('PAD', '2', dict(centerX=1300)),
    ('PAD', '1', dict(hole=dict(holeType='SLOT', width=126, height=126))),
    ('REGION', '0', dict(path=[['CIRCLE', 200, 200, 197]])),
    ('REGION', '3', dict(prohibitType=['COPPER', 'FILL', 'TRACK'])),
    ('REGION', 'rf', dict(layerId=1)), ('REGION', 'rf', dict(prohibitType=['TRACK', 'COPPER'])),
    ('COMPONENT', 'j', dict(angle=270)), ('COMPONENT', 'j', dict(x=650.1)),
    ('LINE', 'a', dict(netName='VBUS')), ('LINE', 'b', dict(width=20)),
    ('LINE', 'c', dict(layerId=1)), ('LINE', 'd', dict(startX=779.9, startY=620.1)),
    ('VIA', 'route', dict(holeDiameter=10)), ('VIA', 'stitch', dict(netName='VBUS')),
    ('VIA', 'stitch', dict(centerX=720.1)),
])
def test_saved_board_drift(coupon, kind, key, change):
    rows, _, _, audit = coupon
    rows[kind][key].update(change)
    with pytest.raises(ValueError):
        audit()


def test_trim_is_local_to_one_layer_and_only_pours(coupon):
    rows, _, _, audit = coupon
    rows['REGION']['cut'] = dict(layerId=1, regionType='PROHIBIT', prohibitType=['COPPER'], locked=True,
                                path=[[500, 701, 'L', 500, 718, 510, 718, 510, 701, 500, 701]])
    assert audit([[1, 500, 701, 510, 718]])['pour_trims'] == 1
    with pytest.raises(ValueError, match='scope'):
        audit([[2, 500, 701, 510, 718]])
    rows['REGION']['cut']['prohibitType'].append('TRACK')
    with pytest.raises(ValueError, match='scope'):
        audit([[1, 500, 701, 510, 718]])


def test_mounting_polygon_must_protect_each_edge(coupon):
    rows, _, _, audit = coupon
    rows['REGION']['0']['path'][0][0] = rows['REGION']['0']['path'][0][-2] = 397
    with pytest.raises(ValueError, match='keepout'):
        audit()


@pytest.mark.parametrize('old,new', [('640.13', '640.12'), ('640.13', '640.14'), ('u1-2', 'u1-3'), ('800 600', '500 600')])
def test_rotated_pad_rounding_nc_and_repeated_contacts(coupon, old, new):
    _, dsn, _, audit = coupon
    dsn.write_text(_DSN.replace(old, new), encoding='utf-8')
    if new == '640.12':  # exactly halfway between representable centers
        assert audit()['ok']
    else:
        with pytest.raises(ValueError, match='DSN pad'):
            audit()


@pytest.mark.parametrize('old,new', [('612.4', '612.5'), ('426.2', '653.8'), ('u1-2', 'u1-2 u1-4'),
                                     ('29.6', '28'), ('29.6 0 0', '29.6 1 0'), ('BottomLayer 29.6', 'TopLayer 29.6')])
def test_footprint_hole_requires_rotated_center_no_net_and_matching_circles(coupon, old, new):
    _, dsn, _, audit = coupon
    dsn.write_text(_DSN.replace(old, new), encoding='utf-8')
    with pytest.raises(ValueError, match='DSN'):
        audit()


@pytest.mark.parametrize('change', [
    dict(hole=dict(holeType='SLOT', width=44, height=27.6)),
    dict(hole=dict(holeType='SLOT', width=63, height=27.6)),
    dict(hole=None, layerId=1), dict(plated=False), dict(padOffsetY=1), dict(relativeAngle=0),
    dict(defaultPad=dict(padType='OVAL', width=47.2, height=71)),
])
def test_shield_slot_drift_with_unchanged_dsn_centres(coupon, change):
    _, _, _, audit = coupon
    with pytest.raises(ValueError, match='plated slot'):
        audit(slot_change=change)


def test_shield_slot_needs_both_dsn_copper_layers(coupon):
    _, dsn, _, audit = coupon
    dsn.write_text(_DSN.replace('rect BottomLayer', 'rect TopLayer'), encoding='utf-8')
    with pytest.raises(ValueError, match='both layers'):
        audit()


def test_repeated_router_branch_is_imported_once(coupon):
    _, dsn, _, audit = coupon
    branch = '(wire (path TopLayer 10000 550000 600000 500000 600000))'
    (dsn.parent / 'projected.ses').write_text(_SES.replace('(via via0', branch + ' (via via0'), encoding='utf-8')
    result = audit()
    assert result['ses_lines'] == 5 and result['lines'] == 4


@pytest.mark.parametrize('i,j,n', [(5, 1, 5.999), (7, 3, 9.999), (12, 7, 9.999)])
def test_clearance_triangle_including_both_sides_of_zone(coupon, i, j, n):
    _, _, matrix, audit = coupon
    matrix[i][j] = n
    with pytest.raises(ValueError, match='clearance'):
        audit()
