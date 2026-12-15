"""Replay the two independent M0 native coupons, including 4.1 rounding ties."""
import json
from pathlib import Path

import pytest

from eda_adapter.v3.parity import _placement, parity
from tools.eda_boundary.native_records import effective_records


_ARCHIVE = Path(__file__).resolve().parents[1] / 'artifacts/v3/039-m0-m1-foundation-and-synthesis'


def _coupon(label, stage='reopened'):
    report = json.loads((_ARCHIVE / 'cad-qualification-r1.json').read_bytes())
    index = 2 if label == 'Q1' else 1
    sch = _ARCHIVE / f'native/sch/Schematic{index}/P1.esch2'
    pcb = _ARCHIVE / f'native/pcb/PCB{index}.epcb2'
    dom = report[stage][label]['pcb']
    # M0 captured the DOM pads but recorded placements and local IDs separately.
    placement = {h['id']: v for h, v in effective_records(pcb, 'PCB') if h['type'] == 'COMPONENT'}
    parts, devices = {}, {}
    for ref, component in dom.items():
        row = report['physical'][label]['parts'][ref]
        sku = row['sku']
        component.update(sku=sku, footprint=row['footprint'])
        component.update((k, placement[component['id']][k]) for k in ('x', 'y', 'angle'))
        if label == 'Q1':
            symbol = {'C25804': 'e23085a8f904493eb2ce369cbc1b267c',
                      'C23162': 'f0d0fbaf53fd47efac1bc2b7375ab3ea'}[sku]
            device_id, fp = report['ids'][sku]
            device = dict(lcsc_id=sku, symbol_uuid=symbol, device_uuid=device_id,
                          footprint_uuid=fp, pins={'1': '1', '2': '2'})
            nets = {'1': '3V3', '2': 'GND'}
        else:
            device = report['library']['parts'][sku]
            nets = dict.fromkeys(device['pins'], '')
        devices[sku] = dict(device, pad_counts=dict.fromkeys(device['pins'], 1))
        parts[ref] = dict(ref=ref, sku=sku, pins=nets)
    return sch, pcb, parts, devices, dom


@pytest.mark.parametrize('stage', ['created', 'reopened'])
def test_connected_shared_footprint_and_all_nc_coupons(stage):
    connected = parity(*_coupon('Q1', stage))
    assert (connected['components'], connected['nets'], connected['pads'], connected['nc']) == (2, 2, 4, 0)
    isolated = parity(*_coupon('Q2', stage))
    assert (isolated['components'], isolated['nets'], isolated['pads'], isolated['nc']) == (4, 0, 22, 22)


def _mutate(tmp_path, source, before, after):
    target = tmp_path / source.name
    text = source.read_text(encoding='utf-8')
    assert before in text
    target.write_text(text.replace(before, after, 1), encoding='utf-8')
    return target


def test_saved_flag_and_pad_are_checked_independently(tmp_path):
    sch, pcb, parts, devices, dom = _coupon('Q1')
    changed = _mutate(tmp_path, sch, '"value":"3V3"', '"value":"GND"')
    with pytest.raises(ValueError, match='SCH net'):
        parity(changed, pcb, parts, devices, dom)
    changed = _mutate(tmp_path, pcb, '"padNet":"3V3"', '"padNet":"GND"')
    with pytest.raises(ValueError, match='saved pad nets'):
        parity(sch, changed, parts, devices, dom)


@pytest.mark.parametrize('kind', ['device', 'symbol', 'footprint'])
@pytest.mark.parametrize('index', [0, 1])
def test_embedded_library_substitution_even_with_unchanged_local_ids(tmp_path, kind, index):
    args = list(_coupon('Q1'))
    source_id = args[3]['C25804'][kind + '_uuid']
    args[index] = _mutate(tmp_path, args[index], source_id + '|', '0' * 32 + '|')
    with pytest.raises(ValueError, match='source UUID'):
        parity(*args)


def test_nc_marker_must_belong_to_its_symbol_pin(tmp_path):
    sch, pcb, parts, devices, dom = _coupon('Q2')
    changed = _mutate(tmp_path, sch, dom['U1']['uid'] + '-e4', dom['J1']['uid'] + '-wrong')
    with pytest.raises(ValueError, match='missing SCH NC'):
        parity(changed, pcb, parts, devices, dom)


@pytest.mark.parametrize('field', ['uid', 'id', 'sku', 'footprint'])
def test_dom_identity_cannot_be_borrowed_from_another_component(field):
    sch, pcb, parts, devices, dom = _coupon('Q2')
    dom['J2'][field] = dom['J1'][field]
    with pytest.raises(ValueError, match='PCB identity'):
        parity(sch, pcb, parts, devices, dom)


def test_import_origin_retains_subgrid_precision():
    row = dict(layerId=1, angle=0, x=4466.065, y=-2371.0124)
    live = dict(angle=0, x=4466.0650000820315, y=-2371.0123999999987,
                pads=[dict(n='1', net='3V3', x=4466.1, y=-2371)])
    pads = {'p': dict(num='1', centerX=0, centerY=0)}
    _placement('BZ1', row, pads, live, {'1': '3V3'})
    live['x'] += .0001
    with pytest.raises(ValueError, match='placement'):
        _placement('BZ1', row, pads, live, {'1': '3V3'})


def test_grid_rounding_does_not_accept_an_adjacent_grid_point():
    sch, pcb, parts, devices, dom = _coupon('Q1')
    dom['R1']['pads'][0]['x'] = 28.0  # Disk 27.871 mil, renderer 27.9 mil.
    with pytest.raises(ValueError, match='displaced DOM pad'):
        parity(sch, pcb, parts, devices, dom)


def test_four_rotated_shell_contacts_cannot_reuse_a_center_or_drop_a_net():
    pads = {i: dict(num='0', centerX=x, centerY=y) for i, (x, y) in
            enumerate([(-10, -30), (-10, 30), (10, -30), (10, 30)])}
    row = dict(layerId=1, x=100, y=100, angle=90)
    live = dict(x=100, y=100, angle=90, pads=[dict(n='0', net='GND', x=x, y=y)
                for x, y in [(70, 90), (130, 90), (70, 110), (130, 110)]])
    _placement('J1', row, pads, live, {'0': 'GND'})
    live['pads'][0]['net'] = ''
    with pytest.raises(ValueError, match='DOM pad net'):
        _placement('J1', row, pads, live, {'0': 'GND'})
    live['pads'][0] = live['pads'][1]
    with pytest.raises(ValueError, match='duplicate or displaced'):
        _placement('J1', row, pads, live, {'0': 'GND'})
