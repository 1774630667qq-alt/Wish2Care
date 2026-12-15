"""Prove the M3 fitted board configurations against a fresh joint C99 host run."""
from __future__ import annotations

from collections import Counter
import os
from pathlib import Path
import re

from wish2care.v3 import build_evidence
from wish2care.v3.firmware_gen_v3 import _core_hashes, generate_family_firmware, run_host
from wish2care.v3.qualification import _selection

from .netlist import board_parts


_SKUS = {
    'RS485Endpoint': ('C8963', 'C22787'),
    'DualRangeCT': ('C7377', 'C128989'),
    'WirelessEndpoint': (),  # Shares the installed ESP32.
}
_RESIDUE = {
    'RS485Endpoint': re.compile(r'RS[-_]?485|SP3485|Serial2|SERIAL_PEERS|drain_serial|res_120|120\s*(?:ohm|Ω)', re.I),
    'DualRangeCT': re.compile(r'DualRangeCT|MCP6002|PJ-?327F|CtSample|(?<![a-z0-9])ct(?![a-z0-9])', re.I),
    'WirelessEndpoint': re.compile(r'WirelessEndpoint|esp[-_]?now|WiFi|RADIO_PEERS|(?:start|drain|receive)_radio', re.I),
}
_SETUP = {
    'RS485Endpoint': ('Serial2.begin(115200, SERIAL_8N1, PIN_RS485_RX, PIN_RS485_TX);',
                      'pinMode(PIN_RS485_DE, OUTPUT);', 'digitalWrite(PIN_RS485_DE, LOW);'),
    'WirelessEndpoint': ('start_radio();',),
    'DualRangeCT': ('config.ct_unbuffered_vref = true;', 'start_ct();'),
}
_TX = {
    'RS485Endpoint': ('digitalWrite(PIN_RS485_DE, HIGH);', 'Serial2.write(data, len);',
                      'Serial2.flush();', 'digitalWrite(PIN_RS485_DE, LOW);'),
    'WirelessEndpoint': ('esp_now_send(everyone, data, len);',),
}


def _requests(board):
    requests = []
    for module in board['modules']:
        block, part = _selection(module)
        hz = next((t.frequency_hz for t in block.resources.ledc_timer
                   if t.candidate_id in (None, part.catalog_id)), None)
        if (module['plugin'] != block.firmware.plugin or module['i2c_addr'] != part.i2c_addr
                or module['frequency_hz'] != hz or (module['ledc_timer'] is None) != (hz is None)
                or (block.name == 'RadarPresence' and module['warmup_ms'] != dict(block.physical.parameters)['warmup_ms'])):
            raise ValueError(f"{module['instance_id']}: firmware does not match fitted hardware")
        requests.append({k: v for k, v in module.items() if k not in ('req_id', 'lcsc_id', 'candidate_name')})
    if requests != board['firmware_requests']:
        raise ValueError(f"{board['board_id']}: inconsistent firmware requests")
    return requests


def _excluded(modules, parts):
    absent = {kind: modules[kind] for kind in _SKUS if not modules[kind]}
    skus = {sku: parts[sku] for kind in absent for sku in _SKUS[kind]}
    if any(skus.values()):
        raise ValueError(f'unfitted hardware in BOM: {skus}')
    return {'skus': skus, 'modules': absent}


def _bindings(ir):
    if ir.get('status') != 'sat':
        raise ValueError('fitted firmware requires a sat family')
    boards = ir['boards']
    ids = {b['board_id']: b['node_id'] for b in boards}
    if (not ids or len(ids) != len(boards) or len(set(ids.values())) != len(ids)
            or ir['topology'] != f'T{len(ids)}' or ir['protocol_version'] != 3
            or len(ir['heartbeat_leases']) != len(ids) or any(row['board_id'] not in ids for row in ir['bom'])
            or any(type(n) is not int or not 1 <= n <= 6 for n in ids.values())):
        raise ValueError('inconsistent family topology, protocol or BOM ownership')
    masks = build_evidence._peer_masks(ir, ids)
    endpoints = sum(mask.bit_count() for peers in masks.values() for mask in peers.values())
    if endpoints != 2 * len(ir['links']) or (len(ids) > 1 and not all(masks.values())):
        raise ValueError('duplicate transport or unlinked node')
    requests, bindings, local = [], {}, {}
    modules, parts = Counter(), Counter()
    for board in boards:
        name = board['board_id']
        # Reconcile every fitted candidate, support placement and GPIO against the M1 contracts.
        fitted = Counter(p['sku'] for p in board_parts(ir, name).values())
        requests.extend(_requests(board))
        kinds = Counter(m['module'] for m in board['modules'])
        for kind, bus in (('RS485Endpoint', 'SERIAL_PEERS'), ('WirelessEndpoint', 'RADIO_PEERS')):
            if kinds[kind] != int(bus in masks[name]):
                raise ValueError(f'{name}: {kind} disagrees with peer mask')
        bindings[name] = {'node_id': ids[name], 'gpio': dict(sorted(board['gpio'].items())),
                          'masks': masks[name], 'modules': dict(kinds)}
        local[name] = _excluded(kinds, fitted)
        modules.update(kinds)
        parts.update(fitted)
    if requests != ir['firmware_requests']:
        raise ValueError('inconsistent family firmware requests')
    return bindings, masks, {**_excluded(modules, parts), 'by_board': local}


def _check_hal(name, main, modules):
    helpers, _, body = main.partition('void setup() {')
    setup, _, loop = body.partition('void loop() {')
    if re.search(r'\bconfig\s*\.\s*(peer_mask|required_mask)\b', main):
        raise ValueError(f'{name}: HAL overrides peer mask')
    for kind, calls in _SETUP.items():
        if kind not in modules:
            continue
        if any(call not in setup for call in calls):
            raise ValueError(f'{name}: missing {kind} setup')
        if kind == 'DualRangeCT':
            if 'drain_ct();' not in loop or 'care_v3_ct_sample(&node,' not in helpers:
                raise ValueError(f'{name}: missing CT sampling')
        else:
            tx = helpers.partition('static void broadcast(')[2]
            if 'hal.broadcast = broadcast;' not in setup or any(call not in tx for call in _TX[kind]):
                raise ValueError(f'{name}: missing {kind} transmission')


def _check_sources(root, manifest, bindings, exclusions):
    files = {path.relative_to(root).as_posix() for path in root.rglob('*') if path.is_file()}
    if files != manifest['sources_sha256_lf'].keys():
        raise ValueError('unexpected or missing generated firmware source')
    wireless_pair = (len(bindings) == 2 and 'whole_home' not in bindings and 'hub' not in bindings
                     and {'DualRangeCT', 'RS485Endpoint'} <= exclusions['modules'].keys())
    for key in sorted(files):
        # The universal core supports other roles. Only its generated wrapper, the host
        # harness and the active per-board sources belong to this fitted project.
        text = (root / key).read_text(encoding='utf-8')
        name, _, filename = key.partition('/')
        absent = exclusions['by_board'][name] if filename else exclusions
        if wireless_pair and re.search(r'whole_home|hub', text, re.I):
            raise ValueError(f'{key}: unexpected wireless hub')
        for kind in absent['modules']:
            if match := _RESIDUE[kind].search(text):
                raise ValueError(f'{key}: unfitted {kind} reference {match.group()}')
        for sku in absent['skus']:
            if re.search(rf'(?<![a-z0-9]){sku}(?![a-z0-9])', text, re.I):
                raise ValueError(f'{key}: unfitted SKU {sku}')
        if filename == 'main.cpp':
            _check_hal(name, text, bindings[name]['modules'])


def _host_proof(root, boards, masks, source):
    host = run_host(root)
    if (host['ok'] is not True or host['status'] != 'pass' or host['returncode'] != 0
            or host['run_returncode'] != 0 or host['warnings'] != 0):
        raise ValueError(f"joint firmware host {host['status']}: {host.get('reason', host.get('stdout'))}")
    counts = host['counts']
    keys = ('nodes', 'cases', 'checks', 'heartbeats', 'events', 'acks')
    # Host stimulus needs a local or directly reachable acknowledgement button.
    pagers = sum(1 << (b['node_id'] - 1) for b in boards if 'ACK_BTN' in b['gpio'])
    sensors = cases = 0
    for board in boards:
        peers = masks[board['board_id']]
        reachable = (1 << (board['node_id'] - 1)) | peers.get('RADIO_PEERS', 0) | peers.get('SERIAL_PEERS', 0)
        channels = sum(r == 'WATER_ADC' or r.startswith('EOLR_ADC') for r in board['gpio'])
        sensors += channels
        if reachable & pagers:
            cases += channels
    if (counts.keys() != set(keys) or host['stdout'] != ' '.join(f'{k}={counts[k]}' for k in keys)
            or counts['nodes'] != len(boards) or counts['checks'] < 2 * len(boards)
            or counts['cases'] != cases or source.count('exercise(&boards[') != cases
            or (len(boards) > 1 and not counts['heartbeats'])):
        raise ValueError('inconsistent joint host coverage')
    if cases and cases == sensors:
        build_evidence._host(host, source, boards, masks)
    return {key: host[key] for key in ('ok', 'status', 'flags', 'warnings', 'returncode', 'run_returncode', 'counts', 'stdout')}


def fitted_firmware(ir: dict, output: Path) -> dict:
    """Generate into an absent directory and return portable, path-free host evidence."""
    root = output.resolve()
    if os.name == 'nt' and not root.is_relative_to(Path('D:/Wish2Care_Toolchains/tmp')):
        raise ValueError('firmware output must be in the D: toolchain temporary directory')
    try:
        bindings, masks, exclusions = _bindings(ir)
        # Host stimulus order follows GPIO dictionary iteration. JSON object order is
        # immaterial, including when a sorted archive is read on another platform.
        boards = [{**b, 'gpio': bindings[b['board_id']]['gpio']} for b in ir['boards']]
        output.mkdir(parents=True, exist_ok=False)
        manifest = generate_family_firmware({**ir, 'boards': boards}, root)
        if manifest['boards'] != list(bindings):
            raise ValueError('generated firmware board membership')
        source = build_evidence._sources(root, manifest, ir, masks, _core_hashes())
        _check_sources(root, manifest, bindings, exclusions)
        host = _host_proof(root, boards, masks, source)
    except FileExistsError as exc:
        raise ValueError('firmware output must be absent') from exc
    except (KeyError, TypeError, AttributeError, IndexError) as exc:
        raise ValueError(f'malformed fitted firmware input: {exc}') from exc
    return {'ok': True, 'boards': manifest['boards'], 'build_ids': manifest['build_ids'],
            'sources_sha256_lf': manifest['sources_sha256_lf'], 'bindings': bindings,
            'exclusions': exclusions, 'host': host}
