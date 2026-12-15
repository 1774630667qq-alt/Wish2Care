"""Offline schematic regressions using the measured 4.1.126 CAD qualification pages."""
import json
from pathlib import Path

import pytest

from eda_adapter.v3 import sch_compiler as sch


_COUPONS = Path(__file__).resolve().parents[1] / 'artifacts/v3/039-m0-m1-foundation-and-synthesis'


def _coupon(label):
    receipt = json.loads((_COUPONS / 'cad-qualification-r1.json').read_bytes())
    name = 'Schematic1' if label == 'Q2' else 'Schematic2'
    docs = sch._documents(_COUPONS / 'native/sch' / name / 'P1.esch2')
    page, = (doc for (kind, _), doc in docs.items() if kind == 'SCH_PAGE')
    attrs = sch._attributes(page)
    parts, live, library = {}, {}, {}
    for ref, component in receipt['reopened'][label]['sch'].items():
        uid = component['id']
        xy = [page['COMPONENT'][uid][axis] for axis in ('x', 'y')]
        pins = [[p[k] for k in ('n', 'x', 'y', 'nc')] for p in component['pins']]
        sku = receipt['created'][label]['placed'][ref]['sku']
        live[ref] = {'id': uid, 'sku': sku, 'pins': pins, 'xy': xy}
        parts[ref] = {'ref': ref, 'sku': sku, 'pins': {n: '' for n, *_ in pins}}
        symbol = docs['SYMBOL', attrs[uid]['Symbol']['value']]
        library[sku] = [*receipt['ids'][sku], sch._source(symbol)]
    evidence = {'parts': live, 'library': library, 'nc': sum(len(p['pins']) for p in live.values())}
    return docs, page, attrs, parts, evidence


def test_rejects_lost_xh_hold_down_mark_even_with_correct_nc_count():
    docs, page, attrs, parts, evidence = _coupon('Q2')
    _, symbols, _ = sch._native_parts(docs, page, attrs, parts, evidence)
    assert {p[0] for p in symbols['C64520']['pins']} == {'1', '2', '3', '4'}
    uid = evidence['parts']['J1']['id']
    mark, = (v['NO_CONNECT'] for k, v in attrs.items() if k.startswith(uid+'-') and v['NO_CONNECT']['x'] == 540)
    mark['y'] += 5
    with pytest.raises(ValueError, match='detached NC'):
        sch._native_parts(docs, page, attrs, parts, evidence)


def test_rejects_wrong_embedded_footprint_and_stale_runtime_coordinates():
    docs, page, attrs, parts, evidence = _coupon('Q2')
    old = evidence['library']['C64520'][1]
    evidence['library']['C64520'][1] = evidence['library']['C161860'][1]
    with pytest.raises(ValueError, match='binding'):
        sch._native_parts(docs, page, attrs, parts, evidence)
    evidence['library']['C64520'][1] = old
    evidence['parts']['U1']['pins'][0][1] += 5
    with pytest.raises(ValueError, match='disk/runtime pins'):
        sch._native_parts(docs, page, attrs, parts, evidence)


def test_conductor_direction_independent_but_missed_hotspot_rejected():
    _, page, attrs, _, _ = _coupon('Q1')
    wires = [[True, [580, 400, 580, 460, 380, 460, 380, 400], [0, 0, '3V3']],
             [True, [620, 400, 620, 340, 420, 340, 420, 400], [0, 0, 'GND']]]
    flags = {(v['x'], v['y']): (uid, attrs[uid]['Name']['value'])
             for uid, v in page['COMPONENT'].items() if 'Global Net Name' in attrs[uid]}
    assert {v[2][2] for v in sch._signed_wires(page, attrs, wires, flags.copy())} == {'GND', '3V3'}
    moved = flags.copy()
    moved[385, 460] = moved.pop((380, 460))
    with pytest.raises(ValueError, match='missing or ambiguous flag'):
        list(sch._signed_wires(page, attrs, wires, moved))
    next(iter(page['LINE'].values()))['startX'] += 5
    with pytest.raises(ValueError, match='altered wire'):
        list(sch._signed_wires(page, attrs, wires, flags))


def test_usb_join_readback_preserves_individual_segments_and_multiplicity():
    # Saved C167321 upper shell branch and the editor's getState_Line order.
    expected = sch._route_key([150, 535, 150, 545, 160, 545, 160, 535])
    measured = [150, 545, 150, 535, 160, 545, 150, 545, 160, 535, 160, 545]
    assert sch._measured_key(measured) == expected
    assert sch._measured_key([measured[:4], measured[4:8], measured[8:]]) == expected
    assert sch._measured_key(measured[:-1] + [550]) != expected
    assert sch._measured_key(measured + measured[:4]) != expected
    with pytest.raises(ValueError, match='incomplete native segment'):
        sch._measured_key(measured[:-2])


def test_power_name_inherits_embedded_visibility_unless_explicitly_hidden():
    docs, page, attrs, _, _ = _coupon('Q1')
    uid, = (key for key, fields in attrs.items() if fields.get('Global Net Name', {}).get('value') == '3V3')
    defaults = sch._attributes(docs['SYMBOL', attrs[uid]['Symbol']['value']])[page['COMPONENT'][uid]['partId']]
    name = attrs[uid]['Name']
    name['valueVisible'] = None
    sch._resolve_visibility(attrs[uid], defaults)
    assert name['valueVisible'] is True
    name['valueVisible'] = False
    sch._resolve_visibility(attrs[uid], defaults)
    assert name['valueVisible'] is False


def test_all_four_usb_shell_contacts_terminate_on_ground_branches():
    # C167321 symbol from the system elib. Repeated numbers share an IR role,
    # but the top and bottom pairs have distinct physical contacts.
    pins = [('B5', -45, 15, 0), ('B6', -45, 5, 0), ('B7', -45, -5, 0), ('B8', -45, -15, 0),
            ('0', -5, 85, 270), ('0', 5, 85, 270), ('0', -5, -85, 90), ('0', 5, -85, 90),
            ('A1', 45, -55, 180), ('A4', 45, -25, 180), ('A5', 45, -15, 180), ('A6', 45, -5, 180),
            ('A7', 45, 5, 180), ('A8', 45, 15, 180), ('A9', 45, 25, 180), ('A12', 45, 55, 180)]
    nets = dict.fromkeys((n for n, *_ in pins), '')
    nets.update({'0': 'GND', 'A1': 'GND', 'A12': 'GND', 'A4': 'VBUS', 'A9': 'VBUS', 'A5': 'CC1', 'B5': 'CC2'})
    part = {'ref': 'J1', 'sku': 'C167321', 'pins': nets, 'catalog_id': 'usb_c_16p'}
    symbol = {'box': [-35, -65, 35, 65], 'pins': pins, 'mpn': '918-418K2023S40001'}
    cell = sch._cell(part, symbol, set())
    ground = [wire['path'] for wire in cell['wires'] if wire['label'][2] == 'GND']
    endpoints = [tuple(xy) for wire in ground for xy in (wire[:2], wire[-2:])]
    for xy in [(-5, 85), (5, 85), (-5, -85), (5, -85)]:
        assert endpoints.count(xy) == 1


def test_text_cannot_cover_another_label_or_wire():
    label = [380, 430, '3V3', 7, 0]
    with pytest.raises(ValueError, match='overlaps wire'):
        sch._check_geometry([], [label], [('R1', [380, 400, 380, 460])], set())
    with pytest.raises(ValueError, match='overlaps GND'):
        sch._check_geometry([], [[385, 430, 'GND', 7, 90], label], [], set())


def test_manhattan_wire_must_stay_outside_body_and_other_wires():
    box = ((390, 396, 410, 404), 'R1')
    with pytest.raises(ValueError, match='wire through R1'):
        sch._check_geometry([box], [], [('R1', [380, 400, 420, 400])], set())
    with pytest.raises(ValueError, match='wire crossing'):
        sch._check_geometry([], [], [('R1', [380, 400, 380, 460]), ('R2', [375, 440, 390, 440])], set())
    with pytest.raises(ValueError, match='non-Manhattan'):
        sch._check_geometry([], [], [('R1', [380, 400, 385, 460])], set())
