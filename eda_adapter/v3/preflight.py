"""Validate a whole solved M1 family before selecting any native board or writing files."""
from __future__ import annotations

from wish2care.v3.firmware_gen_v3 import _identifier
from wish2care.v3.intent import _ZONES
from wish2care.v3.qualification import _bom, _require, _selection
from wish2care.v3.synthesizer import _AWAKE_MS, _HEARTBEAT_MS, _USABLE_UAH, _quote

from .fitted_firmware import _bindings


_FAMILY = {'status', 'exit_code', 'solver', 'topology', 'boards', 'links', 'protocol_version',
           'heartbeat_leases', 'bom', 'pricing', 'firmware_requests', 'battery_estimate'}
_BOARD = {'board_id', 'zone', 'node_id', 'modules', 'gpio', 'firmware_requests', 'reserved_gpio',
          'entryway_confirmation', 'battery_only', 'peak_ma', 'average_ua', 'estimated_autonomy_days',
          'usb_input_peak_ma', 'usb_hold_ma_at_40c'}
_MODULE = {'board_id', 'instance_id', 'module', 'variant', 'plugin', 'candidate', 'gpio', 'i2c_addr',
           'ledc_timer', 'frequency_hz', 'req_id', 'candidate_name', 'lcsc_id'}
_RADAR = _MODULE | {'warmup_ms'}
_BOM = {'board_id', 'instance_id', 'catalog_id', 'lcsc_id', 'library_class', 'quantity', 'unit_fen', 'batch10_fen'}


def _pins(gpio):
    return isinstance(gpio, dict) and all(type(g) is int for g in gpio.values())


def _request_types(requests):
    # Python equality alone would let a bool or float impersonate a GPIO or timer
    # in one of the two serialized copies of an otherwise valid module request.
    _require(isinstance(requests, list), 'expected firmware requests')
    for request in requests:
        _require(_pins(request['gpio']) and all(request.get(k) is None or type(request[k]) is int
                 for k in ('ledc_timer', 'frequency_hz', 'warmup_ms')), 'invalid firmware numeric field')


def _board(board):
    zone = board['board_id']
    _require(board.keys() == _BOARD and zone in _ZONES and board['zone'] == zone, 'invalid board_id or zone')
    _require(isinstance(board['modules'], list) and _pins(board['gpio']) and isinstance(board['reserved_gpio'], list)
             and all(type(g) is int for g in board['reserved_gpio']), f'{zone}: invalid modules or GPIO')
    _require(type(board['entryway_confirmation']) is bool and (not board['entryway_confirmation'] or
             (zone == 'entryway' and {'DOOR_CONTACT', 'MMWAVE_OUT', 'ACK_BTN'} <= board['gpio'].keys())),
             f'{zone}: invalid entryway confirmation')
    _request_types(board['firmware_requests'])
    _request_types(board['modules'])
    timers = set()
    for module in board['modules']:
        _require(module.keys() == (_RADAR if module['module'] == 'RadarPresence' else _MODULE)
                 and isinstance(module['variant'], str), f'{zone}: invalid module fields')
        _identifier(module['instance_id'])
        req = module['req_id']
        _require(req is None or (isinstance(req, str) and req.strip() and req.isprintable()), 'invalid req_id')
        timer = module['ledc_timer']
        if timer is not None:
            _require(0 <= timer < 4 and timer not in timers, f'{zone}: invalid or shared LEDC timer')
            timers.add(timer)


def _power(board):
    # Unlike the benchmark oracle, allow passive transducers and reserved ADCs.
    zone = board['board_id']
    peak = average = 0
    usb = None
    for module in board['modules']:
        block, part = _selection(module)
        if block.name == 'LowDropoutRail':
            limit = part.max_ma
        elif block.name == 'PowerInputUSB':
            usb = dict(block.physical.parameters)
        elif block.name == 'ESP32Controller':
            run_ma = dict(block.physical.parameters)['run_ma']
            average += -(-(run_ma * 1000 * _AWAKE_MS) // _HEARTBEAT_MS)
        if block.electrical.supply_net == '3V3':
            peak += part.max_ma if part.transducer else block.electrical.peak_ma
        average += block.electrical.idle_ua + part.iq_ua
    _require(board['battery_only'] is (zone == 'bathroom') and 'BAT_ADC' in board['gpio'] and peak <= limit,
             f'{zone}: supply or regulator capacity')
    expected = {'peak_ma': peak, 'average_ua': average, 'estimated_autonomy_days': _USABLE_UAH // (24 * average),
                'usb_input_peak_ma': peak + usb['aux_ma'] if usb else None,
                'usb_hold_ma_at_40c': usb['hold_ma_at_40c'] if usb else None}
    _require(all(type(board[k]) is type(v) and board[k] == v for k, v in expected.items())
             and (not usb or board['usb_input_peak_ma'] <= board['usb_hold_ma_at_40c']), f'{zone}: power budget')


def _network(ir, ids):
    leases = {}
    for row in ir['heartbeat_leases']:
        _require(row.keys() == {'board_id', 'node_id', 'heartbeat_ms', 'lease_ms', 'recovery_frames'}
                 and all(type(v) is int for k, v in row.items() if k != 'board_id')
                 and (row['heartbeat_ms'], row['lease_ms'], row['recovery_frames']) == (_HEARTBEAT_MS, 30000, 2),
                 'invalid heartbeat lease')
        leases[row['board_id']] = row['node_id']
    _require(leases == ids, 'heartbeat membership mismatch')
    peers = {zone: set() for zone in ids}
    wired = 0
    for link in ir['links']:
        a, b = link['source'], link['target']
        _require(link.keys() == {'source', 'target', 'protocol'} and a in ids and b in ids
                 and link['protocol'] in ('ESP-NOW', 'RS-485'), 'invalid link')
        if link['protocol'] == 'RS-485':
            wired += 1
            _require(wired == 1 and 'bathroom' not in (a, b), 'invalid RS-485 topology')
        peers[a].add(b)
        peers[b].add(a)
    # Frames are not forwarded. A connected graph alone cannot carry all leases.
    root = 'bedside' if 'bedside' in ids else min(ids)
    _require(peers[root] == ids.keys() - {root}, 'missing direct heartbeat link')
    observers = {b['board_id'] for b in ir['boards'] if {'ACK_BTN', 'MMWAVE_OUT'} & b['gpio'].keys()}
    for board in ir['boards']:
        if 'CT_LO_ADC' in board['gpio'] or board['entryway_confirmation']:
            zone = board['board_id']
            _require(observers - {zone} <= peers[zone], f'{zone}: missing direct occupancy link')


def validate_family(ir: dict) -> list[str]:
    """Check a compile-system result offline and return board IDs in input order."""
    try:
        _require(isinstance(ir, dict) and ir.get('status') == 'sat', 'solved FamilyDesignIR required')
        _require(ir.keys() == _FAMILY and ir['solver'] == 'z3.Optimize' and type(ir['exit_code']) is int
                 and ir['exit_code'] == 0 and type(ir['protocol_version']) is int, 'invalid family header')
        _require(all(isinstance(ir[k], list) for k in ('boards', 'links', 'heartbeat_leases', 'bom'))
                 and 1 <= len(ir['boards']) <= 6, 'invalid family collections')
        ids = {}
        for board in ir['boards']:
            _board(board)
            ids[board['board_id']] = board['node_id']
        _require(len(ids) == len(ir['boards']), 'duplicate board_id')
        _network(ir, ids)
        _request_types(ir['firmware_requests'])
        _require(all(row.keys() == _BOM for row in ir['bom']), 'invalid BOM fields')
        # _bindings expands board_parts for every node and reconciles firmware,
        # protocol masks, endpoint modules, GPIO domains and physical placements.
        _bindings(ir)
        for board in ir['boards']:
            _power(board)
        extended = sorted({part.lcsc_id for part in _bom(ir) if part.library_class == 'Extended Part'})
        pricing = ir['pricing']
        quantity = pricing['order_quantity']
        _require(type(quantity) is int and quantity > 0 and pricing['estimate'] is True
                 and pricing['batch10_estimate'] is True and pricing == _quote(ir['bom'], len(ids), quantity, extended),
                 'inconsistent BOM pricing')
        estimate = ir['battery_estimate']
        _require(estimate.keys() == {'capacity_mah', 'usable_percent', 'awake_ms_per_heartbeat', 'scope'}
                 and (estimate['capacity_mah'], estimate['usable_percent'], estimate['awake_ms_per_heartbeat'])
                 == (3000, 80, _AWAKE_MS) and isinstance(estimate['scope'], str) and estimate['scope'].isprintable()
                 and estimate['scope'].strip(), 'inconsistent battery estimate')
        return list(ids)
    except (KeyError, TypeError, IndexError, AttributeError) as exc:
        raise ValueError('malformed FamilyDesignIR or unknown catalog entry') from exc
