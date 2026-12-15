"""Greenfield native records, including the CAD-Q2 unconnected library coupon."""
from contextlib import closing
import json
import math
from pathlib import Path

import pytest
from shapely.geometry import Point

from tools.eda_boundary.v3_elib import DEFAULT_ELIB, XH_250, _connect, _devices
from wish2care.pcb_projection import MIL
from wish2care.v3.copper import _pad, extract_copper
from wish2care.v3.modules import _ELIB
from wish2care.v3.native import LCSC_TO_CATALOG, _documents, board_from_documents
from wish2care.v3.physical_parts import _parameters, resolve_parts, verify_elib
from wish2care.v3.physics_extractor import Blocked, extract


_PROBES = (Path(__file__).resolve().parents[1] /
           'artifacts/v3/039-m0-m1-foundation-and-synthesis/native/pcb')


def test_unrouted_coupon_preserves_floating_dap_and_xh_mechanical_lands():
    circuit = extract(_PROBES / 'PCB1.epcb2')
    assert {part['lcsc_id'] for part in circuit.parts.values()} == {*XH_250, 'C82227'}
    for ref, part in circuit.parts.items():
        lands = {r['pin']: (r['x_mm'], r['y_mm']) for r in circuit.copper if r['ref'] == ref}
        sku = part['lcsc_id']
        if sku == 'C82227':
            assert part['kind'] == 'SENSOR'
            assert part['source']['attributes']['Voltage-Supply'] == '2.7 V ~ 5.5 V'
            assert lands['7'] == pytest.approx((part['x_mm'], part['y_mm']))
            assert part['pin_nets']['7'] == ''
        else:
            n = XH_250[sku]
            assert part['kind'] == 'CONNECTOR' and part['catalog_id'] == f'conn_xh_{n}p_250'
            assert ref in circuit.board.connectors
            assert set(lands) == {str(i) for i in range(1, n+3)}
            for i in range(1, n):
                assert math.dist(lands[str(i)], lands[str(i+1)]) == pytest.approx(2.5, abs=.01)
    assert all(row['net'] == '' and row['ohm'] is None for row in circuit.copper)
    if DEFAULT_ELIB.is_file():
        report = verify_elib(circuit.parts, DEFAULT_ELIB)
        assert report['ok'] and report['checked'] == 4, report
        circuit.parts['J1']['source']['footprint_source'] = circuit.parts['U1']['source']['footprint_source']
        assert 'conflicting library footprint' in verify_elib(circuit.parts, DEFAULT_ELIB)['error']


def test_explicit_value_and_label_only_resistors_are_checked_independently():
    docs = _documents(_PROBES / 'PCB2.epcb2')
    board = board_from_documents(docs)
    parts = resolve_parts(docs, board)
    assert {ref: p['value_si'] for ref, p in parts.items()} == {'R1': 10000, 'R2': 4700}
    label = docs['DEVICE', parts['R2']['device_uuid']]['META']['META']['attributes']
    assert 'Value' not in label
    label['Value'] = '10kΩ'
    with pytest.raises(ValueError, match='conflicting R value'):
        resolve_parts(docs, board)
    del label['Value']
    del docs['DEVICE', parts['R1']['device_uuid']]['META']['META']['attributes']['Value']
    with pytest.raises(ValueError, match='invalid R value'):
        resolve_parts(docs, board)


def test_missing_or_conflicting_repeated_land_fails_even_on_a_floating_pin():
    docs = _documents(_PROBES / 'PCB1.epcb2')
    board = board_from_documents(docs)
    rows = docs['PCB', board.pcb_uuid]
    pads = docs['FOOTPRINT', board.components['J1']['footprint_uuid']]['PAD']
    key, record = next((k, r) for k, r in board.pad_net_records.items() if r['ref'] == 'J1' and r['pin'] == '4')
    # Make the two physical hold-downs share a printed number, as with a USB shell.
    pads[record['pad_id']]['num'] = '3'
    replacement = json.dumps(['PAD_NET', record['component_id'], '3', record['pad_id']])
    rows['PAD_NET'][replacement] = rows['PAD_NET'].pop(key)
    rows['NET'].clear()
    duplicate = board_from_documents(docs)
    lands = [r for r in extract_copper(docs, duplicate) if (r['ref'], r['pin']) == ('J1', '3')]
    assert len({r['pad_id'] for r in lands}) == 2 and all(r['ohm'] is None for r in lands)
    rows['NET']['["NET","GND"]'] = {}
    rows['PAD_NET'][replacement]['padNet'] = 'GND'
    with pytest.raises(ValueError, match='conflicting PAD_NET'):
        board_from_documents(docs)
    del rows['PAD_NET'][replacement]
    with pytest.raises(ValueError, match='missing PAD_NET'):
        board_from_documents(docs)


def test_non_cardinal_pad_and_component_angles_do_not_rotate_the_offset_twice():
    docs = _documents(_PROBES / 'PCB1.epcb2')
    part = board_from_documents(docs).components['J1']
    pad = next(p for p in docs['FOOTPRINT', part['footprint_uuid']]['PAD'].values() if p['num'] == '1')
    metal = _pad(dict(part, angle=45), dict(pad, padAngle=45))
    x = part['x_mm']/MIL + (pad['centerX'] - pad['centerY']) / math.sqrt(2)
    y = part['y_mm']/MIL + (pad['centerX'] + pad['centerY']) / math.sqrt(2)
    assert (metal.center.x, metal.center.y) == pytest.approx((x, y), abs=1e-6)
    assert metal.surface.contains(Point(x+60, y))
    assert not metal.surface.contains(Point(x, y+60))


def test_passive_buzzer_polygon_keeps_its_clipped_corner_after_rotation():
    # Native 4.1.126 C255316 footprint e8. Its path uses absolute footprint
    # coordinates, including the 151.575 mil offset on both axes.
    shape = {'padType': 'POLYGON', 'path': [190.945, 112.205, 'L', 112.205, 112.205,
             112.205, 190.945, 157.479, 190.945, 190.945, 157.481, 190.945, 112.205]}
    pad = dict(layerId=1, specialPad=[], centerX=151.575, centerY=151.575, padAngle=0, defaultPad=shape)
    part = dict(layer=1, angle=90, x_mm=1000 * MIL, y_mm=500 * MIL)
    metal = _pad(part, pad)
    assert (metal.center.x, metal.center.y) == pytest.approx((848.425, 651.575))
    assert metal.surface.contains(Point(880, 680))
    assert not metal.surface.contains(Point(820, 680))


def test_unknown_device_never_inherits_the_original_model(tmp_path):
    path = tmp_path / 'unknown.epcb2'
    path.write_bytes((_PROBES / 'PCB1.epcb2').read_bytes().replace(b'C82227', b'C999999999'))
    with pytest.raises(Blocked) as error:
        extract(path)
    assert error.value.reason == 'unknown_part_parameter'
    assert error.value.detail['lcsc_id'] == 'C999999999'


# DEVICE.META fields from the 4.1.126 contact coupon, also checked on Linux
# where the editor's SQLite library is unavailable.
@pytest.mark.parametrize('sku,mpn,ratings,model,changed', [
    ('C80270', '0805L100WR', {'Operating Voltage (Max)': '6V', 'Hold Current': '1A', 'Trip Current': '1.95A',
                              'Resistance - Initial (Ri) (Min)': '60mΩ', 'Resistance - Post Trip (R1) (Max)': '210mΩ'},
     ('FUSE', None), {'Hold Current': '500mA'}),
    ('C485517', 'TLV75733PDBVR', {'Output Voltage': '3.3V', 'Dropout Voltage': '475mV@(1A)', 'Output Current': '1A'},
     ('LDO', None), {'Dropout Voltage': '260mV@(200mA)'}),
    ('C255316', 'GSC8530YA-16R2700', {'Oscillator Circuit': '无源(外部驱动)', 'Rated Voltage': '3V', 'Value': '2700Hz'},
     ('PASSIVE_TRANSDUCER', 2700), {'Oscillator Circuit': '有源(内含驱动线路)'}),
])
def test_new_models_reject_substituted_ratings(sku, mpn, ratings, model, changed):
    attrs = {'Supplier': 'LCSC', 'Supplier Part': sku, 'Manufacturer Part': mpn,
             'Add into BOM': 'yes', 'Convert to PCB': 'yes', **ratings}
    assert _parameters(sku, attrs) == model
    with pytest.raises(ValueError, match='conflicting'):
        _parameters(sku, attrs | changed)


def test_canonical_mosfets_require_threshold_and_test_current():
    key = 'Gate Threshold Voltage (Vgs(th)@Id)'
    for sku, mpn, channel, resistance, threshold in (
        ('C15127', 'AO3401A', 'P沟道', '44mΩ@10V,4.3A', '1.3V@250μA'),
        ('C20917', 'AO3400A', 'N沟道', '26.5mΩ@10V,5.7A', '1.5V@250μA'),
    ):
        attrs = {'Supplier': 'LCSC', 'Supplier Part': sku, 'Manufacturer Part': mpn,
                 'Add into BOM': 'yes', 'Convert to PCB': 'yes', 'Type': channel,
                 'Drain Source On Resistance (RDS(on)@Vgs,Id)': resistance, key: threshold}
        assert _parameters(sku, attrs) == (channel[0] + 'MOS', None)
        with pytest.raises(ValueError, match='Gate Threshold Voltage'):
            _parameters(sku, attrs | {key: threshold.split('@')[0]})
        del attrs[key]
        with pytest.raises(ValueError, match='Gate Threshold Voltage'):
            _parameters(sku, attrs)


def test_all_bom_models_use_the_exact_elib_ratings():
    for key, entry in _ELIB.items():
        assert LCSC_TO_CATALOG[entry[0]] == key
    if DEFAULT_ELIB.is_file():
        with closing(_connect(DEFAULT_ELIB)) as con:
            devices = _devices(con, (entry[0] for entry in _ELIB.values()))
            models = {}
            for sku, dev in devices.items():
                attrs = dict(con.execute('SELECT key,value FROM attributes WHERE device_uuid=?', (dev['device_uuid'],)))
                models[sku] = _parameters(sku, attrs)
            assert models['C80270'] == ('FUSE', None)
            assert models['C485517'] == ('LDO', None)
            assert models['C255316'] == ('PASSIVE_TRANSDUCER', 2700)
            assert models['C255327'] == ('BUZZER', 2700)
