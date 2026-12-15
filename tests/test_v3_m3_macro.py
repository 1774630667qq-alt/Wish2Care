"""Offline M3 placement and replay of the board-edge and capacity constraints."""
from contextlib import closing
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
import hashlib
from itertools import combinations
import json
import math

import pytest

from eda_adapter.v3.macro_placer import check_layout, footprint, place
from eda_adapter.v3.netlist import board_parts, native_families
from eda_adapter.v3.parity import _library, _meta
from eda_adapter.v3.project_proof import verify_project
from m3_catalog import archived_projects
from tools.eda_boundary.v3_elib import DEFAULT_ELIB, _component, _connect, lookup_bom
from wish2care.v3.intent import compile_intent
from wish2care.v3.modules import module_library
from wish2care.v3.native import _bind_pads, _documents, _parts
from wish2care.v3.synthesizer import synthesize_family


@pytest.fixture(scope='module')
def boards():
    families = native_families()
    return {(key, b): board_parts(families[key], b) for key, b in (
        ('T1', 'bedside'), ('T2', 'bedside'), ('T2', 'bathroom'),
        ('T4', 'kitchen'), ('T4', 'whole_home'))}


def _pad(origin, sku, num):
    _, x, y, *_ = next(p for p in footprint(sku)['pads'] if p[0] == num)
    for _ in range(origin['angle'] // 90):
        x, y = -y, x
    return x + origin['x'], y + origin['y']


def test_solved_placements_have_assembly_and_mating_clearance(boards):
    for parts in boards.values():
        layout = place(parts)
        assert layout == json.loads(json.dumps(layout, allow_nan=False))
        assert layout['placements'].keys() == parts.keys() == layout['courtyards'].keys()
        for a, b in combinations(layout['courtyards'].values(), 2):
            assert max(a[0] - b[2], b[0] - a[2], a[1] - b[3], b[1] - a[3]) >= 15
        for ref, part in parts.items():
            pos, sku = layout['placements'][ref], part['sku']
            assert all(pos[k] == round(pos[k], 1) for k in ('x', 'y'))
            left, low, right, high = layout['courtyards'][ref]
            for x, y in layout['holes']:
                assert math.hypot(max(left - x, 0, x - right), max(low - y, 0, y - high)) >= 5 / .0254
            if sku in {'C64520', 'C161860', 'C161861', 'C146128'}:
                # Cable end must be closer to the chosen edge than the signal tails.
                tail = _pad(pos, sku, '1')[1]
                land = _pad(pos, sku, str(len(footprint(sku)['pads'])))[1]
                edge = 0 if pos['y'] < layout['height'] / 2 else layout['height']
                assert abs(land - edge) < abs(tail - edge)
                assert min(low, layout['height'] - high) == pytest.approx(30, abs=1)
            elif sku == 'C167321':
                assert pos['angle'] == 0 and low < 0
                assert pos['y'] + footprint(sku)['copper'][1] >= 12
            elif sku == 'C128989':
                assert pos['angle'] == 0 and high > layout['height']
                assert pos['y'] + footprint(sku)['copper'][3] <= layout['height'] - 12
            elif sku == 'C328062':
                a, b, c, d = layout['keepouts'][0]
                assert a < pos['x'] + 275.592 < c == layout['width']
                assert b < pos['y'] - 235.045 < d
                for _, x, y, _, _, (_, w, h), _ in footprint(sku)['pads']:
                    assert (pos['x'] + x + w / 2 < a or pos['y'] + y + h / 2 < b or
                            pos['y'] + y - h / 2 > d)


def test_channel_limits_and_deterministic_bounded_reflow(boards):
    parts = boards['T4', 'whole_home']
    result = place(parts)
    assert place(dict(reversed(parts.items()))) == result
    screen = result['channels']
    assert screen['ok'] and 0 < screen['max_utilization'] <= .75
    assert 0 < screen['expansions'] == len(screen['rejected_peaks']) <= 3
    assert min(screen['rejected_peaks']) > .75
    for row in screen['cuts']:
        for w in (10, 20):
            clearance = Decimal('6.6')
            assert row[f'capacity_{w}'] == sum(
                max(0, math.floor((Decimal(str(width)) - clearance) / (w + clearance)))
                for width in row['widths'])
        assert row['demand'] <= .75 * row['capacity']
    assert check_layout(parts, result)['cuts'] == screen['cuts']
    alternative = place(parts, attempt=2)
    assert alternative['placements'] != result['placements']
    assert alternative['channels']['max_utilization'] <= .75
    with pytest.raises(ValueError, match='attempt'):
        place(parts, attempt=3)


def test_replay_rejects_changed_assembly_geometry_even_with_passing_report(boards):
    parts = boards['T1', 'bedside']
    good = place(parts)
    ref = next(r for r, p in parts.items() if p['sku'] == 'C161861')
    bad = deepcopy(good)
    bad['placements'][ref]['angle'] = 180
    with pytest.raises(ValueError, match='connector|outside board'):
        check_layout(parts, bad)
    bad = deepcopy(good)
    bad['placements'][ref]['x'] = 400
    with pytest.raises(ValueError, match='mounting hole'):
        check_layout(parts, bad)
    bad = deepcopy(good)
    bad['keepouts'][0][0] += 100
    with pytest.raises(ValueError, match='U.FL'):
        check_layout(parts, bad)
    bad = deepcopy(good)
    bad['placements'][ref]['x'] += .01
    with pytest.raises(ValueError, match='grid'):
        check_layout(parts, bad)


def test_alternate_acoustic_and_sensor_parts_keep_nearby_capacitors():
    passive = synthesize_family({'passive_buzzer_required': True, 'requirements': [
        {'zone': 'hallway', 'capability': cap} for cap in ('alert', 'night_light', 'door_contact')]})
    parts = board_parts(passive, 'hallway')
    buzzer, = [r for r, p in parts.items() if p['sku'] == 'C255316']
    clamp, = [r for r, p in parts.items() if p['sku'] == 'C81598' and p['module'] == 'AlertOutput']
    passive_positions = place(parts)['placements']
    for number in ('1', '2'):
        assert math.dist(_pad(passive_positions[buzzer], 'C255316', number),
                         _pad(passive_positions[clamp], 'C81598', number)) < 170
    intent = compile_intent({'requirements': [{'zone': 'bathroom', 'capability': 'environment'}]})
    for _ in range(2):
        days = synthesize_family(intent)['boards'][0]['estimated_autonomy_days']
        intent = replace(intent, battery_autonomy_days_min=days + 1)
    parts = board_parts(synthesize_family(intent), 'bathroom')
    positions = place(parts)['placements']
    ic, = [r for r, p in parts.items() if p['sku'] == 'C82227']
    cap, = [r for r, p in parts.items() if p['module'] == 'EnvironmentalI2C' and p['sku'] == 'C14663']
    assert math.dist(_pad(positions[ic], 'C82227', '5'), _pad(positions[cap], 'C14663', '1')) < 100


def _native_pad(pad):
    # Project the embedded 4.1 pad into footprints.json's footprint-local mil coordinates.
    hole = pad['hole']
    if hole is not None:
        hole = [hole['holeType'], hole['width'], hole['height']]
    shape = pad['defaultPad']
    geometry = [shape['padType'], shape['width'], shape['height']]
    if 'radius' in shape:
        geometry.append(shape['radius'])
    return [pad['num'], pad['centerX'], pad['centerY'], pad['padAngle'], hole, geometry, pad['layerId']]


def _check_native_footprint(sku, device, doc):
    fp = footprint(sku)
    assert fp['uuid'] == device['footprint_uuid']
    assert fp['sha256'] == device['footprint_sha256']
    assert sorted(fp['pads']) == sorted(_native_pad(pad) for pad in doc['PAD'].values()), sku
    holes = []
    for fill in doc['FILL'].values():
        if fill['layerId'] == 12:
            assert fill['netName'] == '' and fill['fillStyle'] == 'SOLID'
            for kind, x, y, radius in fill['path']:
                assert kind == 'CIRCLE' and radius > 0
                holes.append([x, y, radius])
    assert sorted(fp['npth']) == sorted(holes), sku


def _check_native_catalog(parts, devices, sheet, pcb):
    sch, docs = _documents(sheet), _documents(pcb)
    rows, = (doc for (kind, _), doc in docs.items() if kind == 'PCB')
    saved = _parts(rows, docs)
    _bind_pads(rows, docs, saved)
    assert saved.keys() == parts.keys()
    checked = set()
    for ref, part in saved.items():
        sku = part['lcsc_id']
        assert sku == parts[ref]['sku'] and part['pin_nets'] == parts[ref]['pins']
        uid = part['device_uuid']
        attrs = _meta(docs['DEVICE', uid])['attributes']
        assert part['footprint_uuid'] == attrs['Footprint']
        if uid in checked:
            continue
        checked.add(uid)
        device = devices[sku]
        _library(sch, docs, uid, sku, device)
        assert attrs['Manufacturer Part'] == device['manufacturer_part']
        assert attrs['JLCPCB Part Class'] == device['jlcpcb_class']
        assert attrs.get('Supplier Footprint') == device['supplier_footprint']
        assert attrs.get('Datasheet') == device['datasheet']
        assert device['attributes'].items() <= attrs.items()
        _check_native_footprint(sku, device, docs['FOOTPRINT', part['footprint_uuid']])


def test_portable_origins_and_drills_agree_with_the_exact_library_skus():
    for _, folder, report, boards in archived_projects():
        paths = verify_project(folder, report)
        for zone, parts in boards.items():
            _check_native_catalog(parts, report['library']['parts'], *paths[zone])

    if DEFAULT_ELIB.is_file():
        _check_local_footprints()


def _check_local_footprints():
    skus = {c.lcsc_id for b in module_library() for c in (*b.candidates, *b.support_parts)}
    skus.add('C2286')
    with closing(_connect(DEFAULT_ELIB)) as con:
        for sku, part in lookup_bom(skus).items():
            fp = footprint(sku)
            assert fp['uuid'] == part['footprint_uuid']
            _, src = _component(con, fp['uuid'], 4)
            assert fp['sha256'] == hashlib.sha256(src.encode()).hexdigest()
            records = [r for r in map(json.loads, src.strip().splitlines()) if r]
            assert fp['pads'] == [r[5:11] + [r[4]] for r in records if r[0] == 'PAD']
            assert fp['npth'] == [circle[1:] for r in records if r[0] == 'FILL' and r[4] == 12
                                  for circle in r[7]]
