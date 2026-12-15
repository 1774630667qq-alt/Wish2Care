"""Native CAD must reject an inconsistent family before touching any board."""
import json

import pytest

from eda_adapter.v3.preflight import validate_family
from wish2care.v3.benchmarks import BENCHMARK_TEXTS
from wish2care.v3.synthesizer import synthesize_family


@pytest.fixture(scope='module')
def serialized():
    # Independent JSON copies matter: the solver shares GPIO objects with requests.
    return json.dumps(synthesize_family(BENCHMARK_TEXTS['T4']), sort_keys=True)


@pytest.fixture
def family(serialized):
    return json.loads(serialized)


def test_complete_family_in_input_order_without_rewriting_or_resolving(family):
    family['boards'].reverse()
    family['firmware_requests'] = [r for b in family['boards'] for r in b['firmware_requests']]
    before = json.dumps(family)
    assert validate_family(family) == ['whole_home', 'kitchen', 'bedside', 'bathroom']
    assert json.dumps(family) == before


def test_nonbenchmark_sites_passive_carrier_reservations_and_custom_requirements():
    ir = synthesize_family({'requirements': [
        {'zone': 'entryway', 'capability': 'away_confirmation', 'response_zone': 'hallway'},
        {'zone': 'hallway', 'capability': 'night_light', 'req_id': '走廊灯-2'}],
        'passive_buzzer_required': True, 'adc1_channels_min': 3})
    assert validate_family(ir) == ['entryway', 'hallway']
    light, buzzer = (m for m in ir['boards'][1]['modules'] if m['ledc_timer'] is not None)
    for rows in (ir['boards'][1]['modules'], ir['boards'][1]['firmware_requests'], ir['firmware_requests']):
        next(r for r in rows if r['instance_id'] == buzzer['instance_id'])['ledc_timer'] = light['ledc_timer']
    with pytest.raises(ValueError, match='LEDC'):
        validate_family(ir)


def test_valid_alternative_gpio_solution_is_accepted(family):
    b = next(board for board in family['boards'] if board['board_id'] == 'whole_home')
    first, second = b['gpio']['EOLR_ADC'], b['gpio']['EOLR_ADC_2']
    for role, pin in [('EOLR_ADC', second), ('EOLR_ADC_2', first)]:
        b['gpio'][role] = pin
        for rows in (b['modules'], b['firmware_requests'], family['firmware_requests']):
            next(m for m in rows if m['board_id'] == 'whole_home' and role in m['gpio'])['gpio'][role] = pin
    assert validate_family(family) == ['bathroom', 'bedside', 'kitchen', 'whole_home']


@pytest.mark.parametrize('wish', ['厨房自动给药', '床头夜灯和血氧检测', '单板床头8路ADC1模拟通道'])
def test_unsolved_inputs_keep_their_diagnostics(wish):
    result = synthesize_family(wish)
    original = dict(result)
    with pytest.raises(ValueError, match='solved'):
        validate_family(result)
    assert result == original


@pytest.mark.parametrize('path, value', [
    (('status',), 'unknown'), (('boards',), []), (('boards', 0), None),
    (('boards', 0, 'zone'), 'kitchen'), (('boards', 0, 'node_id'), True),
    (('boards', 0, 'modules', 0, 'board_id'), 'bedside'), (('boards', 0, 'modules', 0, 'module'), 'GasValve'),
    (('boards', 0, 'modules', 0, 'candidate'), {}), (('boards', 0, 'modules', 0, 'variant'), None),
    (('boards', 0, 'reserved_gpio'), {}), (('boards', 0, 'gpio', 'BAT_ADC'), 16),
    (('boards', 0, 'entryway_confirmation'), True), (('boards', 0, 'battery_only'), 1),
    (('boards', 0, 'firmware_requests', 0, 'plugin'), 'other'), (('firmware_requests', 0, 'board_id'), 'other'),
    (('links', 0, 'protocol'), 'unknown'), (('links', 0, 'target'), 'other'),
    (('heartbeat_leases', 0, 'board_id'), 'kitchen'), (('heartbeat_leases', 0, 'lease_ms'), 1),
    (('heartbeat_leases', 0, 'node_id'), True), (('bom', 0, 'instance_id'), 'other'),
    (('bom', 0, 'board_id'), 'other'), (('bom', 0, 'unit_fen'), 0), (('bom', 0, 'quantity'), True),
    (('pricing', 'order_total_fen'), 0), (('boards', 1, 'usb_input_peak_ma'), 1),
])
def test_corrupt_siblings_and_unknown_entries_are_rejected(family, path, value):
    row = family
    for key in path[:-1]:
        row = row[key]
    row[path[-1]] = value
    with pytest.raises(ValueError):
        validate_family(family)


@pytest.mark.parametrize('name', ['../other', 'aux', 'COM1', 'hallway\n#define X', 'a:b', ''])
def test_coordinated_board_rename_cannot_escape_output(serialized, name):
    renamed = json.loads(serialized.replace('kitchen', json.dumps(name)[1:-1]))
    with pytest.raises(ValueError, match='board_id'):
        validate_family(renamed)


def test_injected_instance_in_every_copy_and_bom(family):
    owner = family['boards'][0]['modules'][0]['instance_id']
    forged = json.loads(json.dumps(family).replace(owner, 'A/../../other'))
    with pytest.raises(ValueError, match='identifier'):
        validate_family(forged)


def test_omitted_instance_key_is_a_family_error(family):
    del family['boards'][0]['modules'][0]['instance_id']
    with pytest.raises(ValueError):
        validate_family(family)


def test_duplicate_nodes_and_reversed_duplicate_transport(family):
    family['boards'].append(family['boards'][0])
    with pytest.raises(ValueError, match='duplicate'):
        validate_family(family)
    family['boards'].pop()
    radio = next(link for link in family['links'] if link['protocol'] == 'ESP-NOW')
    family['links'].append(dict(source=radio['target'], target=radio['source'], protocol=radio['protocol']))
    with pytest.raises(ValueError, match='duplicate'):
        validate_family(family)


def test_indirect_occupancy_path_is_unsafe_even_when_all_radios_remain(family):
    family['links'].remove({'source': 'bathroom', 'target': 'kitchen', 'protocol': 'ESP-NOW'})
    with pytest.raises(ValueError, match='occupancy'):
        validate_family(family)
