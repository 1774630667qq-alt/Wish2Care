"""Electrical edges at the solved M1 -> native M3 boundary."""
from collections import Counter
from copy import deepcopy
import json
import re

import pytest

from eda_adapter.v3.macro_placer import footprint
from eda_adapter.v3.netlist import _roles, board_parts, checked_bom, native_families
from m3_catalog import archived_projects
from tools.eda_boundary.v3_elib import DEFAULT_ELIB
from wish2care.v3.modules import _ELIB
from wish2care.v3.synthesizer import synthesize_family
from wish2care.z3_architect import ESP32_WROOM_GPIO_SYMBOL_PINS


@pytest.fixture(scope='module')
def families():
    return native_families()


def _pins(parts, sku):
    pins, = (p['pins'] for p in parts.values() if p['sku'] == sku)
    return pins


def test_each_gpio_and_each_bom_placement_survives_json_and_module_reordering(families):
    for ir in families.values():
        serialized = json.loads(json.dumps(ir))
        for board in serialized['boards']:
            name = board['board_id']
            board['modules'].reverse()
            parts = board_parts(serialized, name)
            assert parts == board_parts(ir, name)
            assert all(p['ref'] == ref and re.fullmatch('[A-Z]+[1-9][0-9]*', ref) for ref, p in parts.items())
            expected = Counter()
            for row in ir['bom']:
                if row['board_id'] == name:
                    expected[row['instance_id'], row['lcsc_id']] += row['quantity']
            assert Counter((p['instance_id'], p['sku']) for p in parts.values()) == expected
            mcu = _pins(parts, 'C328062')
            assert mcu.keys() == {str(i) for i in range(1, 40)}
            assert all(mcu[ESP32_WROOM_GPIO_SYMBOL_PINS[gpio]] == role for role, gpio in board['gpio'].items())
            assert mcu['32'] == '' and mcu['39'] == 'GND'
            assert _pins(parts, 'C161861') == {'1': '3V3', '2': 'GND', '3': mcu['35'], '4': mcu['34'], '5': '', '6': ''}
            assert (mcu['35'], mcu['34']) == ('TXD0', 'RXD0')
            nets = Counter(net for p in parts.values() for net in set(p['pins'].values()) if net)
            assert min(nets.values()) >= 2 and 'VIN' not in nets
            for part in parts.values():
                n = {'C64520': 2, 'C161860': 3, 'C161861': 4, 'C146128': 5}.get(part['sku'])
                if n:
                    assert part['pins'][str(n + 1)] == part['pins'][str(n + 2)] == ''


def test_wireless_sentinel_and_dual_supply_bedside(families):
    ir = families['T2']
    assert {link['protocol'] for link in ir['links']} == {'ESP-NOW'}
    assert not {'C8963', 'C22787', 'C7377', 'C128989'} & {row['lcsc_id'] for row in ir['bom']}
    wet = board_parts(ir, 'bathroom')
    bedside = board_parts(ir, 'bedside')
    assert _pins(wet, 'C146128') == {'1': '3V3_RADAR_SW', '2': 'RADAR_RETURN', '3': '', '4': '',
                                     '5': 'RADAR_OUT', '6': '', '7': ''}
    assert {'EOLR_ADC', 'NIGHT_LIGHT_PWM', 'VIB_DRIVE'} <= set(_pins(bedside, 'C328062').values())
    for parts, source in ((wet, 'VBAT'), (bedside, 'VSYS')):
        rail, = (p['pins'] for p in parts.values() if p['catalog_id'].startswith('ldo_'))
        assert rail == {'1': source, '2': 'GND', '3': source, '4': '', '5': '3V3'}
    assert _pins(bedside, 'C15127') == {'1': 'OR_GATE', '2': 'VSYS', '3': 'VBAT'}
    assert _pins(bedside, 'C113952') == {'1': 'VBUS_PROT', '2': 'GND'}
    assert _pins(bedside, 'C80270') == {'1': 'VBUS', '2': 'VBUS_PROT'}
    usb = _pins(bedside, 'C167321')
    assert usb['0'] == 'GND' and {pin for pin, net in usb.items() if not net} == {'A6', 'A7', 'A8', 'B6', 'B7', 'B8'}


def test_repeated_analog_channels_share_only_rails(families):
    parts = board_parts(families['T4'], 'whole_home')
    loops = [p['pins']['1'] for p in parts.values() if p['sku'] == 'C64520' and p['module'] == 'SupervisedLoop']
    assert set(loops) == {'EOLR_ADC', 'EOLR_ADC_2'}
    ir = synthesize_family({'requirements': [{'zone': 'hallway', 'capability': 'appliance_ct'} for _ in range(2)]})
    parts = board_parts(ir, 'hallway')
    groups = {}
    for part in parts.values():
        if part['module'] == 'DualRangeCT':
            groups.setdefault(part['instance_id'], set()).update(part['pins'].values())
    first, second = groups.values()
    assert first & second == {'3V3', 'GND', ''}
    assert {'VREF_DIV', 'CT_HI_ADC', 'CT_LO_ADC', 'CT_FB'} <= first
    assert second - first == {name + '_2' for name in first - second}


def test_selected_passive_acoustic_pads_and_reserved_adc_stay_unwired():
    ir = synthesize_family({'passive_buzzer_required': True, 'adc1_channels_min': 4,
                            'requirements': [{'zone': 'hallway', 'capability': 'alert'}]})
    parts = board_parts(ir, 'hallway')
    assert _pins(parts, 'C255316') == {'1': '3V3', '2': 'BUZZER_LOW', '3': '', '4': ''}
    mcu = _pins(parts, 'C328062')
    assert [mcu[ESP32_WROOM_GPIO_SYMBOL_PINS[g]] for g in ir['boards'][0]['reserved_gpio']] == ['', '']


@pytest.mark.parametrize('field, value', [('quantity', 100), ('lcsc_id', 'C207022'), ('instance_id', 'other')])
def test_bom_drift_is_rejected_even_if_other_support_rows_match(families, field, value):
    ir = deepcopy(families['T1'])
    next(r for r in ir['bom'] if r['lcsc_id'] == 'C80270')[field] = value
    with pytest.raises(ValueError, match='BOM'):
        board_parts(ir, 'bedside')


def test_m1_remap_drives_real_pad_and_illegal_alias_fails(families):
    ir = deepcopy(families['T1'])
    board = ir['boards'][0]
    loop = next(m for m in board['modules'] if m['module'] == 'SupervisedLoop')
    free = next(g for g in (32, 33, 34, 35, 36, 39) if g not in board['gpio'].values())
    old = board['gpio']['EOLR_ADC']
    loop['gpio']['EOLR_ADC'] = board['gpio']['EOLR_ADC'] = free
    mcu = _pins(board_parts(ir, 'bedside'), 'C328062')
    assert mcu[ESP32_WROOM_GPIO_SYMBOL_PINS[free]] == 'EOLR_ADC'
    assert mcu[ESP32_WROOM_GPIO_SYMBOL_PINS[old]] == ''
    loop['gpio']['EOLR_ADC'] = board['gpio']['EOLR_ADC'] = board['gpio']['BAT_ADC']
    with pytest.raises(ValueError, match='duplicate GPIO'):
        board_parts(ir, 'bedside')
    loop['gpio']['EOLR_ADC'] = board['gpio']['EOLR_ADC'] = 16
    with pytest.raises(ValueError, match='invalid GPIO'):
        board_parts(ir, 'bedside')


def _check_terminals(rows):
    assert json.loads(json.dumps(rows, allow_nan=False)) == rows
    usb = rows['C167321']
    assert usb['pad_counts']['0'] == 4 and sum(usb['pad_counts'].values()) == 16
    assert rows['C328062']['pins']['34'] == 'RXD0'
    assert rows['C15127']['pins'] == {'1': 'G', '2': 'S', '3': 'D'}
    for sku, row in rows.items():
        assert row['pins'] == _roles(sku)
        assert row['pad_counts'].keys() == row['pins'].keys()
        assert row['pad_counts'] == Counter(p[0] for p in footprint(sku)['pads'])


def test_fitted_symbol_and_footprint_multiplicity(families):
    archived = {}
    for key, _, report, boards in archived_projects():
        library = report['library']
        assert re.fullmatch('[0-9a-f]{64}', library['sha256'])
        for zone, placements in boards.items():
            assert placements == board_parts(families[key], zone)
            for part in placements.values():
                sku = part['sku']
                row = library['parts'][sku]
                assert (row['lcsc_id'], row['jlcpcb_class'], row['symbol_uuid']) == _ELIB[part['catalog_id']][:3]
                assert part['pins'].keys() == row['pins'].keys()
                assert re.fullmatch('[0-9a-f]{64}', row['symbol_sha256'])
                assert archived.setdefault(sku, row) == row
    _check_terminals(archived)

    if DEFAULT_ELIB.is_file():
        # Include the non-delivered T4 peers in the local library qualification.
        parts = {(key, b['board_id'], ref): p for key, ir in families.items() for b in ir['boards']
                 for ref, p in board_parts(ir, b['board_id']).items()}
        rows = checked_bom(parts)
        _check_terminals(rows)
        assert archived == {sku: rows[sku] for sku in archived}
        del next(p for p in parts.values() if p['sku'] == 'C64520')['pins']['4']
        with pytest.raises(ValueError, match='logical terminals'):
            checked_bom(parts)
