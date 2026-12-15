"""Offline checks on a USB CC1 escape extracted from a real 4.1.126 export."""
from __future__ import annotations

import json

import pytest

from eda_adapter.v3 import dynamic_freerouting as router


# CC1 and the adjacent NC USB land share their stack. Values in DSN are mil,
# while the session is the corresponding FreeRouting 2.6 output in 1/1000 mil.
_LAYOUT = dict(width=2165.35, height=1653.54, holes=[], keepouts=[])
_DSN = '''(PCB "USB"
  (resolution mil 1000)
  (structure (boundary (path signal 0 0 0 0 1653.54 2165.35 1653.54 2165.35 0 0 0))
    (via via0) (grid wire 0.25) (rule (clear 6.03))
    (layer TopLayer (type signal)) (layer BottomLayer (type signal)))
  (placement (component u1 (place u1 0 0 front 0)))
  (library (image u1 (pin usb 24 200.8 953.7) (pin usb 25 181.1 953.7)
    (pin resistor 13 480.34 1230))
    (padstack via0 (shape (circle TopLayer 24)) (shape (circle BottomLayer 24)))
    (padstack usb (shape (polygon TopLayer 0.1 -5.5 -25.6 -5.5 25.6 5.5 25.6 5.5 -25.6 -5.5 -25.6)))
    (padstack resistor (shape (polygon TopLayer 0.1 -15.88 -17.01 -15.88 17.01 15.88 17.01 15.88 -17.01 -15.88 -17.01))))
  (network (net CC1 (pins u1-24 u1-13))) (wiring))'''
_SES = '''(session USB (base_design USB) (routes (resolution mil 1000)
    (library_out (padstack via0 (shape (circle TopLayer 24000 0 0))
                                 (shape (circle BottomLayer 24000 0 0))))
    (network_out (net CC1
      (wire (path BottomLayer 10000 205887 911396 451549 1157058 451549 1230000))
      (wire (path TopLayer 10000 452843 1230000 451549 1230000))
      (wire (path TopLayer 10000 205887 911396 200800 916483))
      (wire (path TopLayer 10000 200800 953700 200800 916483))
      (via via0 205887 911396)
      (wire (path TopLayer 10000 480300 1230000 452843 1230000))
      (via via0 451549 1230000)))))'''


def _project(session):
    _, names, via, fixed, _ = router._prepare(_DSN, _LAYOUT, {})
    doc = router._parse(session)
    nets = router._session(doc, 'USB', names, via)
    tracks = list(router._copper(nets, names, via, {}))
    router._project(nets, router._grid_solution(fixed, tracks))
    return router._emit(doc)


def test_rebase_preserves_every_world_vertex_and_nc_land():
    source = _DSN.replace('200.8 953.7', '200.84 953.67')
    counts = {}
    doc, _, _, original, _ = router._prepare(source, _LAYOUT, counts)
    assert counts['rebased'] == 2
    library = router._one(doc, 'library')
    first, nc, last = router._rows(router._one(library, 'image'), 'pin')
    assert first[3:] == ['200.8', '953.7'] and last[3:] == ['480.3', '1230.0']
    assert nc[1:] == ['usb', '25', '181.1', '953.7']
    stacks = {s[1]: s for s in router._rows(library, 'padstack')}
    for pin, copper in zip([first, nc, last], original):
        shape = router._one(stacks[pin[1]], 'shape')[1]
        geometry, _ = router._shape(shape, *map(float, pin[3:]))
        assert geometry.equals_exact(copper.geometry, 1e-9)


def test_projection_keeps_shared_junctions_and_merges_subgrid_segments():
    raw = _SES.replace('205887 911396 451549', '205887 911396 205887.5 911396.5 451549')
    assert router.audit_session(_DSN, raw, _LAYOUT)['summary']['off_grid']
    projected = _project(raw)
    report = router.audit_session(_DSN, projected, _LAYOUT)
    assert report['ok'] and report['counts']['lines'] == 6
    assert report['counts']['vias'] == 2 and not report['summary']['open_nets']
    # Same x/y on opposite copper layers requires actual plated connectivity.
    start = projected.index('(via via0')
    broken = projected[:start] + projected[projected.index(')', start)+1:]
    assert router.audit_session(_DSN, broken, _LAYOUT)['summary']['open_nets'] == {'CC1': 1}


def test_copper_audit_detects_keepouts_nc_clearance_and_wrong_width():
    projected = _project(_SES)
    # A bottom wire crosses this region. No via or endpoint lies inside it.
    rf = dict(_LAYOUT, keepouts=[[300, 1000, 320, 1040]])
    hole = dict(_LAYOUT, holes=[[335, 1030]])
    for layout in (rf, hole):
        assert router.audit_session(_DSN, projected, layout)['summary']['violations']
    near_nc = _DSN.replace('181.1 953.7', '185.2 953.7')
    assert router.audit_session(near_nc, projected, _LAYOUT)['summary']['violations']
    with pytest.raises(ValueError, match='trace width'):
        router.audit_session(_DSN.replace('CC1', 'VBUS'), projected.replace('CC1', 'VBUS'), _LAYOUT)


@pytest.mark.parametrize('native', [True, False])
def test_both_faces_of_mechanical_slot_require_twelve_mil(native):
    # The bottom diagonal passes the cutout between two distant vias. At
    # 1049.9 mil its gap is 11.60 mil, larger than ordinary copper spacing.
    if native:
        source = _DSN.replace('(image u1', '(image u1 (pin npth 28 300 1049.9)').replace(
            '(padstack via0', '(padstack npth (shape (circle TopLayer 29.6 0 0)) '
            '(shape (circle BottomLayer 29.6 0 0))) (padstack via0')
    else:
        holes = ''.join(f'(keepout J1_NPTH0_{side} (circle {side} 29.6 300 1049.9))'
                        for side in ('TopLayer', 'BottomLayer'))
        source = _DSN.replace('(structure', '(structure ' + holes)
    projected = _project(_SES)
    result = router.audit_session(source, projected, _LAYOUT)
    assert not result['ok'] and result['summary']['violations'] == 1
    cleared = source.replace('1049.9', '1050.5')
    assert router.audit_session(cleared, projected, _LAYOUT)['ok']


def test_rejects_shifted_origin_and_nc_pad_inside_rf_keepout():
    projected = _project(_SES)
    layout = dict(_LAYOUT, keepouts=[[180, 940, 182, 960]])
    assert router.audit_session(_DSN, projected, layout)['summary']['violations']
    with pytest.raises(ValueError, match='outline'):
        router.audit_session(_DSN.replace('480.34 1230', '480.34 2883.54'), projected, layout)


def test_archive_grid_checks_only_surviving_pcb_copper(tmp_path):
    path = tmp_path / 'sample.epcb2'
    line = dict(layerId=1, startX=200.8, startY=916.5, endX=205.9, endY=911.4)

    def record(kind, key, body):
        data = '' if body is None else json.dumps(body)
        with path.open('a', encoding='utf-8') as stream:
            stream.write(f'{json.dumps(dict(type=kind, id=key))}||{data}|\n')

    record('DOCHEAD', 'pcb', {'docType': 'PCB'})
    record('LINE', 'wire', line)
    record('VIA', 'via', dict(centerX=205.887, centerY=911.396))
    assert router.audit_grid(path)['off_grid'] == 2
    record('VIA', 'via', dict(centerX=205.9, centerY=911.4))
    assert router.audit_grid(path)['ok']
    record('LINE', 'wire', dict(line, endY=911.5))
    assert router.audit_grid(path)['invalid_segments'] == 1
    record('LINE', 'wire', None)
    assert not router.audit_grid(path)['ok']


def test_route_rejects_overloaded_channel_before_creating_outputs(tmp_path):
    destination = tmp_path / 'route'
    report = router.route(tmp_path/'missing.dsn', destination,
                          dict(_LAYOUT, ok=True, channels={'ok': True, 'max_utilization': 0.751}))
    assert not report['ok'] and 'channel' in report['error']
    assert not destination.exists()
