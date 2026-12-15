"""Lower a solved FamilyDesignIR to logical pins, then check the fitted elib records."""
from __future__ import annotations

from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path

from tools.eda_boundary.v3_elib import (
    DEFAULT_ELIB, XH_250, _ROLES, _component, _connect, lookup_bom,
)
from wish2care.v3.benchmarks import BENCHMARK_TEXTS
from wish2care.v3.modules import module_by_name, module_library
from wish2care.v3.synthesizer import _domain, synthesize_family
from wish2care.z3_architect import ADC1_VALID_GPIOS, ESP32_WROOM_GPIO_SYMBOL_PINS


NATIVE_TEXTS = {
    'T1': BENCHMARK_TEXTS['T1'],
    'T2': BENCHMARK_TEXTS['T2'] + '床头拉绳监督回路、柔光夜灯。',
    'T4': BENCHMARK_TEXTS['T4'],
}


def native_families() -> dict[str, dict]:
    """Keep the whole family solution, including T4's peers of the kitchen node."""
    families = {}
    for label, text in NATIVE_TEXTS.items():
        ir = synthesize_family(text)
        if ir['status'] != 'sat' or ir['topology'] != label:
            raise ValueError(f'{label}: native wish did not solve to its intended topology')
        families[label] = ir
    return families


# These are library NAMEs in terminal-number order. A symbol number may identify
# several physical lands only for the four shell contacts of this USB receptacle.
_USB = {'0': '0', 'A1': 'GND', 'A4': 'VBUS', 'A5': 'CC1', 'A6': 'DP1', 'A7': 'DN1',
        'A8': 'SBU1', 'A9': 'VBUS', 'A12': 'GND', 'B5': 'CC2', 'B6': 'DP2', 'B7': 'DN2', 'B8': 'SBU2'}
_ROLES_BY_SKU = {
    **_ROLES,
    'C328062': ('GND', '3V3', 'EN', 'SENSOR_VP', 'SENSOR_VN', 'IO34', 'IO35', 'IO32', 'IO33',
                'IO25', 'IO26', 'IO27', 'IO14', 'IO12', 'GND', 'IO13', 'SD2', 'SD3', 'CMD', 'CLK',
                'SD0', 'SD1', 'IO15', 'IO2', 'IO0', 'IO4', 'IO16', 'IO17', 'IO5', 'IO18', 'IO19',
                'NC', 'IO21', 'RXD0', 'TXD0', 'IO22', 'IO23', 'GND', 'GND'),
    'C15127': ('G', 'S', 'D'), 'C20917': ('G', 'S', 'D'),
    'C2480': ('K', 'A'), 'C81598': ('K', 'A'), 'C2286': ('A', 'K'),
    'C318884': ('A', 'B', 'C', 'D'),
    'C128989': ('GND(MIC)', 'MIC(GND)', 'RT', 'LET', 'DETECT'),
    'C7377': ('OUTA', '-INA', '+INA', '-VSS', '+INB', '-INB', 'OUTB', 'VDD'),
    'C8963': ('RO', 'RE#', 'DE', 'DI', 'GND', 'A', 'B', 'VCC'),
}
_XH = {**XH_250, 'C146128': 5}
_PREFIX = {'usb': 'J', 'conn': 'J', 'jack': 'J', 'cc': 'R', 'res': 'R', 'cap': 'C',
           'diode': 'D', 'led': 'D', 'tvs': 'D', 'pptc': 'F', 'pmos': 'Q', 'nmos': 'Q',
           'buzzer': 'BZ', 'passive': 'BZ', 'sw': 'SW', 'ldo': 'U', 'mcu': 'U',
           'temp': 'U', 'opamp': 'U', 'rs485': 'U'}
_RAILS = {'3V3', 'GND', 'VBUS', 'VBUS_PROT', 'VBAT', 'VSYS'}


def _roles(sku: str) -> dict[str, str]:
    if sku == 'C167321':
        return _USB
    if sku in _ROLES_BY_SKU:
        return {str(i): role for i, role in enumerate(_ROLES_BY_SKU[sku], 1)}
    # XH has two mechanical pads. The remaining numeric symbols are dipoles.
    return {str(i): str(i) for i in range(1, _XH.get(sku, 0) + 3)}


def _supply(board: dict) -> str:
    counts = Counter(m['module'] for m in board['modules'])
    usb, cell = counts['PowerInputUSB'], counts['BatterySupply']
    if (counts['LowDropoutRail'] != 1 or counts['ESP32Controller'] != 1
            or not (usb or cell) or max(usb, cell) > 1 or counts['PowerORing'] != int(usb and cell)
            or board['battery_only'] != (not usb)):
        raise ValueError(f"{board['board_id']}: inconsistent controller or supply chain")
    return 'VSYS' if usb and cell else 'VBUS_PROT' if usb else 'VBAT'


def _fitted(board: dict):
    """Assign the same references even if a JSON producer reorders the modules."""
    order = {block.name: i for i, block in enumerate(module_library())}
    seen, channels = set(), Counter()
    for m in sorted(board['modules'], key=lambda m: (order[m['module']], m['variant'], m['instance_id'])):
        ident, name, variant = m['instance_id'], m['module'], m['variant']
        if not ident or ident in seen or m['board_id'] != board['board_id']:
            raise ValueError(f'{ident}: duplicate or misplaced module instance')
        seen.add(ident)
        block = module_by_name(name, None if variant == 'default' else variant)
        candidate = next((p for p in block.candidates if p.catalog_id == m['candidate']), None)
        if candidate is None or candidate.lcsc_id != m['lcsc_id']:
            raise ValueError(f'{ident}: unknown or mismatched M1 candidate')
        channels[name, variant] += 1
        channel = channels[name, variant]
        suffix = '' if channel == 1 else f'_{channel}'
        if suffix and name not in ('SupervisedLoop', 'DualRangeCT'):
            raise ValueError(f'{ident}: duplicate singleton module')
        expected = {request.role + suffix for request in block.resources.gpio}
        if expected != m['gpio'].keys():
            raise ValueError(f'{ident}: GPIO roles disagree with the module contract')
        for request in block.resources.gpio:
            role = request.role + suffix
            gpio = m['gpio'][role]
            if type(gpio) is not int or gpio not in _domain(request) or board['gpio'].get(role) != gpio:
                raise ValueError(f'{ident}: invalid GPIO assignment {role}={gpio}')
        yield m, suffix, (candidate, *block.support_parts)


def _pin_map(sku: str, pin_map: tuple, vin: str, suffix: str) -> dict[str, str]:
    pins = {}
    for number, net in pin_map:
        if number in pins:
            raise ValueError(f'{sku}: duplicate logical pin {number}')
        if net is None:
            pins[number] = ''
        elif net == 'VIN':
            pins[number] = vin
        else:
            pins[number] = net if net in _RAILS else net + suffix
    if pins.keys() != _roles(sku).keys():
        raise ValueError(f'{sku}: missing or unexpected terminal number')
    if sku in _XH and any(pins[str(i)] for i in (_XH[sku] + 1, _XH[sku] + 2)):
        raise ValueError(f'{sku}: connected XH hold-down')
    return pins


def board_parts(ir: dict, board_id: str) -> dict[str, dict]:
    """Expand fitted placements without editor or local library access. Empty net means NC."""
    boards = [b for b in ir.get('boards', ()) if b['board_id'] == board_id]
    if ir.get('status') != 'sat' or len(boards) != 1:
        raise ValueError(f'{board_id}: expected one solved board')
    board = boards[0]
    vin = _supply(board)
    bom = Counter()
    for row in ir['bom']:
        if row['board_id'] == board_id:
            qty = row['quantity']
            if type(qty) is not int or qty < 1:
                raise ValueError(f'{board_id}: invalid BOM quantity')
            bom[row['instance_id'], row['catalog_id'], row['lcsc_id'], row['library_class'], qty] += 1

    parts, numbers, assignments = {}, Counter(), {}
    for module, suffix, fitted in _fitted(board):
        ident = module['instance_id']
        for role, gpio in module['gpio'].items():
            if gpio in assignments:
                raise ValueError(f'{ident}: duplicate GPIO {gpio}')
            assignments[gpio] = role
        for item in fitted:
            if not item.quantity:  # ESP-NOW shares the installed controller.
                continue
            key = ident, item.catalog_id, item.lcsc_id, item.library_class, item.quantity
            if not bom[key]:
                raise ValueError(f'{ident}: missing or mismatched BOM entry for {item.catalog_id}')
            bom[key] -= 1
            prefix = _PREFIX[item.catalog_id.partition('_')[0]]
            for pin_map in item.pin_maps:
                numbers[prefix] += 1
                ref = f'{prefix}{numbers[prefix]}'
                pins = _pin_map(item.lcsc_id, pin_map, vin, suffix)
                parts[ref] = {'ref': ref, 'sku': item.lcsc_id, 'module': module['module'],
                              'instance_id': ident, 'pins': pins, 'catalog_id': item.catalog_id}
                if item.catalog_id == 'mcu_esp32_wroom_32u':
                    controller = pins
    if any(bom.values()):
        raise ValueError(f'{board_id}: extra BOM entries')
    reserved = board['reserved_gpio']
    if (len(assignments) != len(board['gpio']) or len(set(reserved)) != len(reserved)
            or any(g in assignments or g not in ADC1_VALID_GPIOS for g in reserved)):
        raise ValueError(f'{board_id}: conflicting GPIO reservations or unbound roles')
    for gpio, role in assignments.items():
        pad = ESP32_WROOM_GPIO_SYMBOL_PINS[gpio]
        if controller[pad]:
            raise ValueError(f'{board_id}: GPIO {gpio} collides with {controller[pad]}')
        controller[pad] = role

    # Two pads shorted inside a package do not make a routed branch.
    drops = Counter(net for part in parts.values() for net in set(part['pins'].values()) if net)
    floating = sorted(net for net, count in drops.items() if count < 2)
    if floating:
        raise ValueError(f'{board_id}: floating nets {floating}')
    return parts


def _records(source: str):
    for line in source.splitlines():
        if line.strip() and (record := json.loads(line)):
            yield record


def _check_library_pins(sku: str, symbol: str, footprint: str) -> dict[str, int]:
    roles = _roles(sku)
    expected = Counter(roles.keys())
    if sku == 'C167321':
        expected['0'] = 4
    pins, attrs = set(), {}
    for row in _records(symbol):
        if row[0] == 'PIN':
            if row[1] in pins:
                raise ValueError(f'{sku}: duplicate symbol primitive')
            pins.add(row[1])
        elif row[0] == 'ATTR' and row[3] in ('NAME', 'NUMBER'):
            fields = attrs.setdefault(row[2], {})
            if row[3] in fields:
                raise ValueError(f'{sku}: duplicate pin attribute')
            fields[row[3]] = row[4]
    if pins != attrs.keys() or any(p.get('NAME') != roles.get(p.get('NUMBER')) for p in attrs.values()):
        raise ValueError(f'{sku}: symbol role mismatch')
    pads = {}
    for row in _records(footprint):
        if row[0] == 'PAD':
            if row[1] in pads:
                raise ValueError(f'{sku}: duplicate footprint primitive')
            pads[row[1]] = row[5]
    if Counter(p['NUMBER'] for p in attrs.values()) != expected or Counter(pads.values()) != expected:
        raise ValueError(f'{sku}: symbol or footprint terminal multiplicity mismatch')
    return dict(expected)


def checked_bom(parts: dict[str, dict], db: Path = DEFAULT_ELIB) -> dict[str, dict]:
    """Reconcile the complete logical pin set against both actual immutable elib documents."""
    if not parts:
        raise ValueError('empty native BOM')
    blocks = (*module_library(), module_by_name('AlertOutput', 'indicator'), module_by_name('AlertOutput', 'vibration'))
    catalog = {(b.name, p.catalog_id): p for b in blocks for p in (*b.candidates, *b.support_parts) if p.quantity}
    devices = lookup_bom((p['sku'] for p in parts.values()), db)
    for part in parts.values():
        sku = part['sku']
        device = devices[sku]
        item = catalog.get((part['module'], part['catalog_id']))
        if (item is None or (item.lcsc_id, item.symbol_uuid, item.library_class) !=
                (sku, device['symbol_uuid'], device['jlcpcb_class'])):
            raise ValueError(f'{sku}: fitted part disagrees with the library')
        if part['pins'].keys() != _roles(sku).keys() or (sku == 'C167321' and part['pins']['0'] != 'GND'):
            raise ValueError(f'{sku}: invalid logical terminals')
    with closing(_connect(Path(db))) as con:
        for sku, device in devices.items():
            _, symbol = _component(con, device['symbol_uuid'], 2)
            _, footprint = _component(con, device['footprint_uuid'], 4)
            device.update(pins=_roles(sku), pad_counts=_check_library_pins(sku, symbol, footprint),
                          symbol_sha256=sha256(symbol.encode()).hexdigest(),
                          footprint_sha256=sha256(footprint.encode()).hexdigest())
    return devices
