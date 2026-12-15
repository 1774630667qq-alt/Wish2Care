"""M3 firmware follows fitted endpoints, even for two different T2 families."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest

from eda_adapter.v3.fitted_firmware import fitted_firmware
from eda_adapter.v3.netlist import native_families
from wish2care.v3 import firmware_gen_v3
from wish2care.v3.synthesizer import synthesize_family


@pytest.fixture(scope='module')
def families():
    return native_families()


def test_wireless_proof_covers_both_boards_and_is_relocatable(families, tmp_path):
    ir = families['T2']
    root = tmp_path / 'first'
    report = fitted_firmware(ir, root)
    assert report['ok'] and set(report['boards']) == {'bathroom', 'bedside'}
    counts = report['host']['counts']
    assert counts['nodes'] == counts['cases'] == 2
    assert counts['heartbeats'] == 14 and counts['events'] >= 2 and counts['acks'] == 2
    assert report['exclusions']['skus'] == {'C8963': 0, 'C22787': 0, 'C7377': 0, 'C128989': 0}
    assert report['exclusions']['modules'] == {'RS485Endpoint': 0, 'DualRangeCT': 0}
    for board in ir['boards']:
        name = board['board_id']
        binding = report['bindings'][name]
        peer, = (b for b in ir['boards'] if b['board_id'] != name)
        assert binding['masks'] == {'RADIO_PEERS': 1 << (peer['node_id'] - 1)}
        assert binding['gpio'] == board['gpio']
        assert report['exclusions']['by_board'][name]['skus'] == report['exclusions']['skus']
    for relative, digest in report['sources_sha256_lf'].items():
        assert sha256((root / relative).read_bytes().replace(b'\r\n', b'\n')).hexdigest() == digest
    assert len(set(report['build_ids'].values())) == 2
    encoded = json.dumps(report, allow_nan=False)
    assert json.loads(encoded) == report and tmp_path.name not in encoded
    assert not {'gcc', 'log_sha256', 'log_path'} & report['host'].keys()
    restored = json.loads(json.dumps(ir, sort_keys=True))
    assert fitted_firmware(restored, tmp_path / 'second') == report


def test_no_radio_or_ct_on_standalone_bedside(families, tmp_path):
    report = fitted_firmware(families['T1'], tmp_path / 'local')
    assert report['bindings']['bedside']['masks'] == {}
    assert report['exclusions']['modules']['WirelessEndpoint'] == 0
    assert report['host']['counts']['cases'] == 1 and report['host']['counts']['heartbeats'] == 0


def test_shared_host_can_exercise_ct_and_wired_peers_without_fitting_them_everywhere(families, tmp_path):
    report = fitted_firmware(families['T4'], tmp_path / 'mixed')
    local = report['exclusions']['by_board']
    assert report['exclusions']['skus'] == {}
    assert local['kitchen']['skus'] == {'C8963': 0, 'C22787': 0}
    assert local['bedside']['skus'] == {'C7377': 0, 'C128989': 0}
    assert local['whole_home']['modules'] == {}
    assert set(report['bindings']['whole_home']['masks']) == {'SERIAL_PEERS', 'RADIO_PEERS'}
    assert report['host']['counts']['nodes'] == 4


@pytest.mark.parametrize('redundant', [False, True])
def test_two_nodes_can_request_ct_with_or_without_wiring(redundant, tmp_path):
    ir = synthesize_family({'requirements': [
        {'zone': 'whole_home', 'capability': 'appliance_ct', 'response_zone': 'bedside'},
        {'zone': 'bedside', 'capability': 'human_ack'}],
        'allow_wired_rs485': redundant, 'redundant_links_required': redundant})
    report = fitted_firmware(ir, tmp_path / 'meter')
    assert report['host']['counts']['cases'] == 0
    assert report['bindings']['whole_home']['modules']['DualRangeCT'] == 1
    assert report['exclusions']['skus'] == ({} if redundant else {'C8963': 0, 'C22787': 0})


def test_refuses_previous_output_even_if_empty(families, tmp_path):
    with pytest.raises(ValueError, match='absent'):
        fitted_firmware(families['T1'], tmp_path)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('fault', ['gpio', 'request', 'endpoint', 'bom', 'unowned'])
def test_ir_drift_rejected_before_generation(families, tmp_path, fault):
    ir = deepcopy(families['T2'])
    if fault == 'gpio':
        ir['boards'][0]['gpio']['RS485_DE'] = 25
    elif fault == 'request':
        ir['firmware_requests'].append({'module': 'DualRangeCT'})
    elif fault == 'endpoint':
        ir['links'].append({**ir['links'][0], 'protocol': 'RS-485'})
    else:
        ir['bom'].append({**ir['bom'][0], 'lcsc_id': 'C7377',
                          'board_id': 'whole_home' if fault == 'unowned' else 'bathroom'})
    with pytest.raises(ValueError, match='GPIO|requests|peer mask|BOM'):
        fitted_firmware(ir, tmp_path / 'drift')
    assert not (tmp_path / 'drift').exists()


@pytest.mark.parametrize('label,board,residue', [
    ('T2', 'bedside', 'C8963'), ('T2', 'bathroom', 'C22787'), ('T2', 'bedside', 'C7377'),
    ('T2', 'bathroom', 'C128989'), ('T2', 'bedside', 'PJ-327F'), ('T2', 'bathroom', 'res_120_basic'),
    ('T4', 'kitchen', 'Serial2.begin(115200);'), ('T4', 'bedside', 'start_ct();'),
    ('T1', 'bedside', 'esp_now_init();'),
])
def test_unfitted_hal_rejected_even_with_consistent_source_hashes(families, tmp_path, monkeypatch, label, board, residue):
    device = firmware_gen_v3._device

    def contaminated(plan, masks, pwm):
        text = device(plan, masks, pwm)
        if plan['board_id'] == board:
            return text.replace('void setup() {', 'void setup() {\n    ' + residue)
        return text

    monkeypatch.setattr(firmware_gen_v3, '_device', contaminated)
    with pytest.raises(ValueError, match=rf'{board}/main.cpp: unfitted'):
        fitted_firmware(families[label], tmp_path / 'leak')


@pytest.mark.parametrize('fault', ['pin', 'mask', 'radio', 'override'])
def test_generated_pin_mask_or_sender_drift_cannot_pass_host(families, tmp_path, monkeypatch, fault):
    config = firmware_gen_v3._config

    def changed(board, masks):
        files = config(board, masks)
        if fault == 'override':
            files['main.cpp'] = files['main.cpp'].replace('_config(boot);', '_config(boot); config.peer_mask = 0;')
        elif fault == 'radio':
            files['main.cpp'] = files['main.cpp'].replace('esp_now_send(everyone, data, len);', '')
        else:
            key = 'RADIO_PEERS' if fault == 'mask' else 'PIN_' + next(iter(board['gpio']))
            files['board_pins.h'] = files['board_pins.h'].replace(f'#define {key} ', f'#define {key} 99')
        return files

    monkeypatch.setattr(firmware_gen_v3, '_config', changed)
    with pytest.raises(ValueError, match='pin definitions|transmission|overrides peer mask'):
        fitted_firmware(families['T2'], tmp_path / 'drift')
