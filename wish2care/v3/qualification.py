"""Independent acceptance checks on M1 solutions, generated firmware and estimates."""
from __future__ import annotations

from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import os
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory

from tools.eda_boundary.v3_elib import DEFAULT_ELIB, lookup_bom
from ..z3_architect import (
    ADC1_VALID_GPIOS, ESP32_WROOM_GPIO_SYMBOL_PINS, FLASH_SPI_GPIOS, INPUT_ONLY_GPIOS,
    RTC_WAKE_SAFE_GPIOS, STRAPPING_GPIOS, UART0_CONSOLE_GPIOS,
)
from .benchmarks import BENCHMARK_TEXTS
from .firmware_gen_v3 import generate_family_firmware
from .intent import compile_intent, intent_qualification
from .modules import module_by_name
from .synthesizer import synthesize_family


_SITES = {
    'T1': {'bedside'},
    'T2': {'bathroom', 'bedside'},
    'T3': {'bathroom', 'bedside', 'whole_home'},
    'T4': {'bathroom', 'bedside', 'whole_home', 'kitchen'},
}
_INPUT_ERRORS = (KeyError, ValueError, TypeError, IndexError, AttributeError, OSError)


def _benchmark_intent(label):
    """Keep the acceptance oracle independent of the parser's interpretation."""
    intent = compile_intent(BENCHMARK_TEXTS[label])
    needs = [('bedside', 'alert'), ('bedside', 'human_ack')]
    if label == 'T1':
        needs.extend([('bedside', 'night_light'), ('bedside', 'supervised_loop')])
        _require(intent.budget_rmb_max == 160, 'T1 budget recognition')
    else:
        needs.append(('bedside', 'vibration'))
        needs.extend(('bathroom', cap) for cap in ('environment', 'water_leak', 'door_contact', 'radar_presence'))
    if label == 'T2':
        _require(intent.battery_autonomy_days_min == 180 and intent.prefer_wireless and not intent.allow_wired_rs485,
                 'T2 autonomy or wireless requirement')
    if label in ('T3', 'T4'):
        needs.extend(('whole_home', cap) for cap in ('appliance_ct', 'supervised_loop', 'supervised_loop'))
        _require(intent.redundant_links_required and intent.blackout_guide_required, 'redundancy or blackout guide')
    if label == 'T4':
        needs.extend([('kitchen', 'water_leak'), ('kitchen', 'appliance_ct')])
    _require(intent.order_quantity == 10 and Counter((r.zone, r.capability) for r in intent.requirements) == Counter(needs)
             and all(r.response_zone == 'bedside' and r.confirmation == 'button' for r in intent.requirements),
             f'{label}: incomplete benchmark graph')
    return intent


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _money(value, fen):
    return type(value) in (int, float) and Decimal(str(value)) == Decimal(fen).scaleb(-2)


def _selection(module):
    variant = module['variant']
    block = module_by_name(module['module'], None if variant == 'default' else variant)
    part, = (p for p in block.candidates if p.catalog_id == module['candidate'])
    _require(part.lcsc_id == module['lcsc_id'] and part.name == module['candidate_name'],
             f"{module['instance_id']}: invalid candidate identity")
    return block, part


def _bom(ir):
    """Derive every fitted placement from its owner, including support parts."""
    expected = {}
    owners = set()
    for board in ir['boards']:
        for module in board['modules']:
            owner = module['instance_id']
            _require(owner not in owners and board['board_id'] == module['board_id'], f'{owner}: BOM owner')
            owners.add(owner)
            block, selected = _selection(module)
            for part in (selected, *block.support_parts):
                if part.quantity:
                    expected[board['board_id'], owner, part.catalog_id] = part
    _require(expected and len(expected) == len(ir['bom']), 'missing or extra BOM rows')
    for row in ir['bom']:
        key = row['board_id'], row['instance_id'], row['catalog_id']
        part = expected.pop(key)
        for field in ('quantity', 'unit_fen', 'batch10_fen', 'lcsc_id', 'library_class'):
            value = getattr(part, field)
            _require(type(row[field]) is type(value) and row[field] == value, f'{key}: BOM {field}')
        yield part


def _price_evidence(part, device):
    sku = part.lcsc_id
    _require(device['lcsc_id'] == sku and device['symbol_uuid'] == part.symbol_uuid and
             device['jlcpcb_class'] == part.library_class in ('Basic Part', 'Extended Part'),
             f'{sku}: elib identity/class')
    offer = device.get('offer')
    if offer:
        # Only the advertised CNY amount is an offer. USD tiers supply a ratio.
        tiers = dict(offer['jlcpcb_tiers_usd_1e4'])
        ten = tiers[max(q for q in tiers if q <= 10)]
        unit = int((Decimal(offer['price_rmb']) * 100).to_integral_value(rounding=ROUND_HALF_UP))
        batch = (unit * ten + tiers[1] // 2) // tiers[1]
        _require(type(offer['min_buy']) is int and offer['min_buy'] > 0
                 and unit == part.unit_fen and batch == part.batch10_fen,
                 f'{sku}: advertised or tier-derived price')
    else:
        _require(part.unit_fen == part.batch10_fen > 0, f'{sku}: unsupported discount')
    return {'class': device['jlcpcb_class'], 'device_uuid': device['device_uuid'],
            'unit_fen': part.unit_fen, 'batch10_fen': part.batch10_fen,
            'min_buy': offer['min_buy'] if offer else None, 'in_stock': offer['in_stock'] if offer else None,
            'basis': 'allowance' if not offer else 'CNY offer / JLCPCB tier ratio'}


def _quote(ir, library, evidence, quantity):
    pricing = ir['pricing']
    basis = pricing['basis']
    _require(pricing['estimate'] is True and pricing['batch10_estimate'] is True and pricing['currency'] == 'CNY'
             and isinstance(basis, str) and all(s in basis for s in (
                 '1–9 use unit_fen', '>=10 use batch10_fen', 'JLCPCB 10:1 USD tier ratios',
                 'flat engineering allowances', 'Excludes off-board loads, battery cells, shipping and taxes',
                 'round up to whole fen')), 'incomplete estimate scope')
    single = batch = placements = 0
    extended = set()
    ordered = Counter()
    for part in _bom(ir):
        sku = part.lcsc_id
        if sku not in evidence:
            evidence[sku] = _price_evidence(part, library[sku])
        record = evidence[sku]
        _require((record['class'], record['unit_fen'], record['batch10_fen']) ==
                 (part.library_class, part.unit_fen, part.batch10_fen), f'{sku}: inconsistent SKU pricing')
        if record['class'] == 'Extended Part':
            extended.add(sku)
        single += part.quantity * record['unit_fen']
        batch += part.quantity * record['batch10_fen']
        placements += part.quantity
        ordered[sku] += part.quantity * quantity
    for sku, count in ordered.items():
        minimum = evidence[sku]['min_buy']
        _require(minimum is None or count >= minimum, f'{sku}: order below observed minimum')
    amounts = _amounts(pricing, len(ir['boards']), quantity, single, batch, extended)
    return {**amounts, 'placements': placements, 'extended_skus': sorted(extended)}


def _amounts(pricing, boards, quantity, single, batch, extended):
    # Fee schedule in fen per unique extended SKU across the entire family.
    _require(sorted(pricing['extended_skus']) == sorted(extended), 'extended SKU union')
    fees = pricing['changeovers']
    _require(sorted(row['lcsc_id'] for row in fees) == sorted(extended) and
             all(type(row['fee_fen']) is int and row['fee_fen'] == 2000 for row in fees), 'changeover ledger')
    setup = 2000 * len(extended)
    fabrication = 3000 * boards
    total = quantity * (fabrication + (single if quantity < 10 else batch)) + setup
    amounts = {
        'order_quantity': quantity, 'order_total_fen': total, 'order_unit_fen': -(-total // quantity),
        'changeover_fen': setup, 'fabrication_per_board_fen': 3000, 'fabrication_fen': fabrication,
        'bom_unit_fen': single, 'bom_batch10_unit_fen': batch,
        'pcba_first_article_fen': single + fabrication + setup,
        'pcba_batch10_total_fen': (batch + fabrication) * 10 + setup,
        'pcba_batch10_unit_fen': batch + fabrication + setup // 10,
    }
    for field, amount in amounts.items():
        _require(type(pricing[field]) is int and pricing[field] == amount, field)
    for tier in ('order_unit', 'bom_unit', 'pcba_batch10_unit', 'pcba_first_article'):
        _require(_money(pricing[tier + '_rmb'], amounts[tier + '_fen']), tier + '_rmb')
    return amounts


def verify_quotes(families: dict) -> dict:
    """Verify all public families against one read-only lookup of their exact SKUs."""
    evidence, summaries = {}, {}
    stage = 'families'
    try:
        _require(families.keys() == _SITES.keys(), 'expected T1..T4')
        stage = 'lceda-std.elib'
        library = lookup_bom({r['lcsc_id'] for ir in families.values() for r in ir['bom']}, db=DEFAULT_ELIB)
        for stage, sites in _SITES.items():
            ir = families[stage]
            _require(ir['status'] == 'sat' and ir['topology'] == stage and len(ir['boards']) == len(sites)
                     and {b['board_id'] for b in ir['boards']} == sites, 'quote topology')
            summaries[stage] = _quote(ir, library, evidence, 10)
    except (sqlite3.Error, OSError) as exc:
        return {'ok': False, 'status': 'BLOCKED', 'stage': stage, 'error': str(exc)[:400]}
    except _INPUT_ERRORS + (ArithmeticError,) as exc:
        return {'ok': False, 'status': 'FAIL', 'stage': stage, 'error': str(exc)[:400]}
    return {'ok': True, 'status': 'PASS', 'library': DEFAULT_ELIB.name, 'skus': evidence,
            'estimate': True, 'basis': families['T1']['pricing']['basis'], 'families': summaries}


_ALLOWED = ESP32_WROOM_GPIO_SYMBOL_PINS.keys() - FLASH_SPI_GPIOS - STRAPPING_GPIOS - UART0_CONSOLE_GPIOS
_CAPABILITY = {'AlertOutput': 'alert', 'HumanAck': 'human_ack', 'WaterSense': 'water_leak',
               'EnvironmentalI2C': 'environment', 'DoorContact': 'door_contact', 'RadarPresence': 'radar_presence',
               'DualRangeCT': 'appliance_ct', 'SupervisedLoop': 'supervised_loop', 'NightLight': 'night_light'}


def _resources(board):
    site = board['zone']
    pins, timers = {}, set()
    channels = Counter()
    peak = idle = limit = 0
    usb = False
    for module in board['modules']:
        block, part = _selection(module)
        owner = module['instance_id']
        _require(module['plugin'] == block.firmware.plugin and module['i2c_addr'] == part.i2c_addr, owner)
        if part.transducer:
            _require(part.lcsc_id == 'C255327', 'expected active buzzer')
        if block.name == 'RadarPresence':
            _require(module['warmup_ms'] == dict(block.physical.parameters)['warmup_ms'] > 0, 'radar warm-up')
        if block.name == 'LowDropoutRail':
            limit = part.max_ma
        if block.name == 'PowerInputUSB':
            usb = True
            _require(any(p.lcsc_id == 'C80270' and p.pin_maps == ((('1', 'VBUS'), ('2', 'VBUS_PROT')),)
                         for p in block.support_parts), f'{site}: USB input protection')
        if block.electrical.supply_net == '3V3':
            peak += part.max_ma if part.transducer else block.electrical.peak_ma
        idle += block.electrical.idle_ua + part.iq_ua
        _require(len(module['gpio']) == len(block.resources.gpio), f'{owner}: GPIO count')
        for request in block.resources.gpio:
            channels[request.role] += 1
            n = channels[request.role]
            role = request.role if n == 1 else f'{request.role}_{n}'
            pin = module['gpio'][role]
            _require(type(pin) is int and pin in _ALLOWED and pin not in pins.values() and
                     (not request.adc1 or pin in ADC1_VALID_GPIOS) and (not request.rtc or pin in RTC_WAKE_SAFE_GPIOS)
                     and (request.direction == 'in' or pin not in INPUT_ONLY_GPIOS), f'{owner}: {role} GPIO{pin}')
            pins[role] = pin
        timer = module['ledc_timer']
        if block.name == 'NightLight':
            _require(type(timer) is int and 0 <= timer < 4 and timer not in timers and module['frequency_hz'] == 5000,
                     f'{owner}: LEDC')
            timers.add(timer)
        else:
            _require(timer is None and module['frequency_hz'] is None, f'{owner}: unexpected carrier')
    _require(board['gpio'] == pins and not board['reserved_gpio'], f'{site}: board GPIO')
    # 80 mA for 20 ms per 10 s heartbeat, 3000 mAh at 80% usable capacity.
    average = idle + 160
    days = 2_400_000 // (24 * average)
    _require(peak == board['peak_ma'] <= limit and board['average_ua'] == average and
             board['estimated_autonomy_days'] == days, f'{site}: supply capacity or autonomy')
    if usb:
        _require(peak + 1 == board['usb_input_peak_ma'] <= board['usb_hold_ma_at_40c'] == 820,
                 f'{site}: USB protection at 40 C')
    else:
        _require(board['usb_input_peak_ma'] is board['usb_hold_ma_at_40c'] is None, f'{site}: unexpected USB')
    return days


def _solution(ir, intent, sites, receiver='bedside'):
    """Check requested functions at their physical sites, independently of board count."""
    boards = ir['boards']
    _require(intent.status == 'ok' and set(intent.zones) == sites and len(boards) == len(sites) and
             {b['board_id'] for b in boards} == sites and ir['topology'] == f'T{len(sites)}' and
             ir['status'] == 'sat' and ir['exit_code'] == 0 and ir['solver'] == 'z3.Optimize', 'topology')
    ids = {b['board_id']: b['node_id'] for b in boards}
    _require(all(type(n) is int and 1 <= n <= 6 for n in ids.values()) and len(set(ids.values())) == len(ids)
             and ir['protocol_version'] == 3 and len(ir['heartbeat_leases']) == len(ids)
             and {l['board_id']: l['node_id'] for l in ir['heartbeat_leases']} == ids and
             all((l['heartbeat_ms'], l['lease_ms'], l['recovery_frames']) == (10000, 30000, 2)
                 for l in ir['heartbeat_leases']), 'lease membership or timing')
    links = {(site, receiver, 'ESP-NOW') for site in sites - {receiver}}
    if 'whole_home' in sites:
        links.add(('whole_home', receiver, 'RS-485'))
    for sensor in intent.requirements:
        if sensor.capability == 'radar_presence':
            for load in intent.requirements:
                if load.capability == 'appliance_ct' and load.zone != sensor.zone:
                    links.add((sensor.zone, load.zone, 'ESP-NOW'))
    _require(Counter((l['source'], l['target'], l['protocol']) for l in ir['links']) == Counter(links), 'transport')
    requests = []
    required = Counter((r.zone, r.capability, r.req_id) for r in intent.requirements)
    if intent.blackout_guide_required:
        required[receiver, 'night_light', None] += 1
    if not any(r.capability == 'alert' for r in intent.requirements) and len(sites) > 1:
        required[receiver, 'alert', None] += 1
    actual = Counter()
    days = {}
    for board in boards:
        zone = board['board_id']
        _require(zone == board['zone'] and board['battery_only'] is (zone == 'bathroom'), f'{zone}: site/supply')
        infrastructure = Counter(BatterySupply=1, LowDropoutRail=1, ESP32Controller=1)
        if zone != 'bathroom':
            infrastructure.update(['PowerInputUSB', 'PowerORing'])
        if len(sites) > 1:
            infrastructure['WirelessEndpoint'] = 1
        if 'whole_home' in sites and zone in ('whole_home', receiver):
            infrastructure['RS485Endpoint'] = 1
        local = []
        indicators = Counter()
        for m in board['modules']:
            local.append({k: v for k, v in m.items() if k not in ('candidate_name', 'lcsc_id', 'req_id')})
            kind = m['module']
            if kind not in _CAPABILITY:
                _require(m['req_id'] is None, 'infrastructure assigned to request')
                infrastructure[kind] -= 1
            elif m['variant'] == 'indicator':
                indicators[m['req_id']] += 1
            else:
                capability = 'vibration' if m['variant'] == 'vibration' else _CAPABILITY[kind]
                actual[zone, capability, m['req_id']] += 1
        _require(not any(infrastructure.values()) and
                 indicators == Counter(req for site, cap, req in required if site == zone and cap == 'alert'),
                 f'{zone}: infrastructure or indicators')
        _require(board['firmware_requests'] == local, f'{zone}: firmware requests')
        requests.extend(local)
        days[zone] = _resources(board)
    _require(actual == required and requests == ir['firmware_requests'], 'functional bindings')
    _require(days.get('bathroom', 0) >= intent.battery_autonomy_days_min, 'autonomy target')
    placements = sum(part.quantity for part in _bom(ir))
    return {'sites': sorted(sites), 'nodes': ids,
            'links': [{'source': a, 'target': b, 'protocol': p} for a, b, p in sorted(links)], 'modules': len(requests),
            'gpio': {b['zone']: b['gpio'] for b in boards}, 'placements': placements, 'nominal_days': days}


def _sources(root, ir):
    """Read materialized files, including host stimulus and device initialization."""
    files = {p.relative_to(root).as_posix(): p.read_text(encoding='utf-8') for p in root.rglob('*')
             if p.suffix in ('.c', '.cpp', '.h', '.ini')}
    expected = {'host.c', 'platformio.ini', 'shared_core.c'}
    for board in ir['boards']:
        site = board['board_id']
        expected.update(f'{site}/{name}' for name in ('module_config.c', 'module_config.h', 'board_pins.h',
                                                     'main.cpp', 'build_id.h'))
        header = files[f'{site}/board_pins.h']
        pins = re.findall(r'^#define PIN_(\w+) (\d+)$', header, re.M)
        _require(Counter((role, int(pin)) for role, pin in pins) == Counter(board['gpio'].items()),
                 f'{site}: emitted GPIO assignments')
        config = files[f'{site}/module_config.c']
        table = re.findall(r'^\s*\{"(\w+)", "(\w+)", "(\w+)", [^}]+\},$', config, re.M)
        _require(Counter(table) == Counter((m['instance_id'], m['module'], m['candidate']) for m in board['modules']),
                 f'{site}: emitted module instances')
        _require(f"{site}_modules[{len(table)}]" in files[f'{site}/module_config.h'], f'{site}: table size')
    _require(files.keys() == expected, 'missing or unexpected source files')
    if ir['topology'] == 'T2':
        forbidden = r'RS-?485|SP3485|CT_HI|CT_LO|DualRangeCT|ct_window|MCP6002|res_120|Hub|whole_home|Serial2'
        _require(not any(re.search(forbidden, text, re.I) for text in files.values()), 'wireless firmware residue')
        _require(not {'C8963', 'C22787', 'C128989', 'C7377'} & {row['lcsc_id'] for row in ir['bom']}, 'wireless BOM')
    # Per-board build IDs cover the whole family. They cannot prove a functional change.
    ids = set()
    for board in ir['boards']:
        header = files[f"{board['board_id']}/build_id.h"]
        digest, = re.findall(r'^#define CARE_BUILD_ID "W2C_V3_BUILD_ID=([0-9a-f]{64})"$', header, re.M)
        _require(digest not in ids, 'duplicate build identity')
        ids.add(digest)
    return files


def _delta(base, changed, before, after, role, direction):
    small, large, absent, present = (base, changed, before, after) if direction == 1 else (changed, base, after, before)

    def modules(ir):
        return {m['instance_id']: (m['module'], m['variant'], m['candidate'], m['req_id'], tuple(sorted(m['gpio'])))
                for b in ir['boards'] for m in b['modules']}

    def gpio(ir):
        return {(b['zone'], k): v for b in ir['boards'] for k, v in b['gpio'].items()}

    old, new = modules(small), modules(large)
    added, = new.keys() - old.keys()
    first, last = gpio(small), gpio(large)
    loop = role == 'EOLR_ADC_2'
    kind = ('SupervisedLoop', 'default') if loop else ('AlertOutput', 'vibration')
    _require(old.items() <= new.items() and new[added][:2] == kind and new[added][-1] == (role,) and
             last.keys() == first.keys() | {('bedside', role)} and ('bedside', role) not in first, 'module/GPIO delta')

    def rows(ir):
        return Counter((r['board_id'], r['instance_id'], r['lcsc_id'], r['quantity']) for r in ir['bom'])

    expected = {'C64520', 'C25804', 'C31850'} if loop else {'C64520', 'C20917', 'C25803', 'C81598'}
    _require(rows(large) == rows(small) + Counter(('bedside', added, sku, 1) for sku in expected), 'BOM delta')
    field = 'eolr[1]' if loop else 'vibration'
    binding = f'cfg.{field} = PIN_{role};'
    config = 'bedside/module_config.c'
    _require(present[config].splitlines().count('    ' + binding) == 1 and
             f'cfg.{field} =' not in absent[config] and
             not any(f'PIN_{role}' in text or added in text for text in absent.values()), 'configuration delta')
    target = 'host.c' if loop else 'bedside/main.cpp'
    use = '.node.config.eolr[1], 600);' if loop else 'pinMode(PIN_VIB_DRIVE, OUTPUT);'
    _require(present[target].count(use) == 1 and use not in absent[target], 'missing functional source delta')
    modifications = {name: [sha256(src.encode()).hexdigest() for src in (before[name], after[name])]
                     for name in before if before[name] != after[name]}
    identities = {name: modifications.pop(name) for name in before if name.endswith('/build_id.h')}
    _require(modifications.keys() == {config, 'bedside/module_config.h', 'bedside/board_pins.h', target},
             'unexpected changed files')
    return {'instance': added, 'module_delta': direction, 'gpio': role, 'gpio_delta': direction,
            'pin': last['bedside', role], 'placement_delta': direction * len(expected), 'skus': sorted(expected),
            'reassigned': {k: [v, last[s, k]] if direction == 1 else [last[s, k], v]
                           for (s, k), v in first.items() if last[s, k] != v},
            'binding': binding, 'changed_sha256_lf': modifications, 'build_id_sha256_lf': identities}


def _conflicts(conflicts, families):
    adc = synthesize_family('单板床头6路ADC1模拟通道')
    board, = adc['boards']
    _require(adc['status'] == 'sat' and set(board['reserved_gpio']) | set(board['gpio'].values()) == set(ADC1_VALID_GPIOS),
             'six-channel feasible witness')
    budget = families['T1']['pricing']
    _require(conflicts['budget']['minimum_order_fen'] == budget['order_total_fen'] > 5000 * 10
             and conflicts['budget']['budget_fen'] == 5000 and conflicts['budget']['order_quantity'] == 10,
             'budget lower bound')
    checks = {
        'budget': ({'budget_rmb_max', 'minimum_order_cost'}, None, budget),
        'adc1': ({'adc1_channels_min', 'adc1_capacity:bedside'}, 'adc1_channels_min', adc['pricing']),
        'autonomy': ({'battery_autonomy_days_min:bathroom', 'required_modules', 'installation_zones'},
                     'battery_autonomy_days_min:bathroom', families['T2']['pricing']),
    }
    _require(conflicts.keys() == checks.keys(), 'conflict cases')
    for name, (required, relaxed, reference) in checks.items():
        result = conflicts[name]
        core = set(result['unsat_core'])
        # Tracked Z3 cores need not be minimal. Require the contradictory subset,
        # and verify its price against a feasible solution with the bound relaxed.
        _require(result['status'] == 'unsat' and result['exit_code'] == 2 and 'boards' not in result
                 and len(core) == len(result['unsat_core']) and required <= core and
                 all(isinstance(item, str) and item for item in core) and
                 _money(result['minimum_feasible_cost'], reference['order_unit_fen']) and
                 (not relaxed or (result['relaxed_constraints'] == [relaxed] and result['cost_basis'] == 'relaxed bounds only')),
                 f'{name}: conflict core or minimum cost')
    return {name: {'unsat_core': result['unsat_core'], 'minimum_feasible_cost': result['minimum_feasible_cost'],
                   'relaxed_constraints': result.get('relaxed_constraints', [])} for name, result in conflicts.items()}


def _unseen():
    text = '厨房漏水传到走廊，走廊夜灯和按键确认，只用无线'
    intent = compile_intent(text)
    witness = _solution(synthesize_family(intent), intent, {'kitchen', 'hallway'}, 'hallway')
    _require('WATER_ADC' in witness['gpio']['kitchen'] and
             {'NIGHT_LIGHT_PWM', 'ACK_BTN', 'BUZZER_PWM'} <= witness['gpio']['hallway'].keys(), 'unseen functions')
    witness['text'] = text
    return witness


def verify_synthesis(report, generated: Path) -> dict:
    """Use existing benchmark projects and emit only the two counterfactuals."""
    stage = 'qualification'
    try:
        families = report['families']
        _require(report['ok'] is True and families.keys() == _SITES.keys(), 'incomplete synthesis report')
        language = intent_qualification()
        _require(language['status'] == 'PASS', 'intent equivalence and guards')
        results, sources, deltas = {}, {}, {}
        for stage, sites in _SITES.items():
            ir = families[stage]
            results[stage] = _solution(ir, _benchmark_intent(stage), sites)
            files = _sources(generated / stage, ir)
            if stage in ('T1', 'T2'):
                sources[stage] = files
        stage = 'benchmark constraints'
        t1 = families['T1']['pricing']
        _require(0 < t1['pcba_batch10_unit_fen'] == t1['order_unit_fen'] <= 16000 and
                 _money(t1['pcba_batch10_unit_rmb'], t1['pcba_batch10_unit_fen']), 'T1 budget')
        _require(results['T2']['nominal_days']['bathroom'] >= 180, 'T2 autonomy')
        results['T1']['pcba_batch10_unit_fen'] = t1['pcba_batch10_unit_fen']
        stage = 'conflicts'
        conflicts = _conflicts(report['conflicts'], families)
        stage = 'unseen'
        witness = _unseen()
        temporary = Path('D:/Wish2Care_Toolchains/tmp') if os.name == 'nt' else None
        with TemporaryDirectory(prefix='v3-delta-', dir=temporary) as work:
            for stage, role, direction in [('T1_second_loop', 'EOLR_ADC_2', 1), ('T2_no_vibration', 'VIB_DRIVE', -1)]:
                name = stage[:2]
                ir = report['counterfactuals'][stage]
                text = report['counterfactual_texts'][stage]
                _require(isinstance(text, str), 'counterfactual must originate from text')
                intent = compile_intent(text)
                _solution(ir, intent, _SITES[name])
                root = Path(work) / name
                generate_family_firmware(ir, root)
                deltas[stage] = _delta(families[name], ir, sources[name], _sources(root, ir), role, direction)
    except _INPUT_ERRORS + (RuntimeError,) as exc:
        return {'ok': False, 'status': 'FAIL', 'stage': stage, 'error': str(exc)[:400]}
    return {'ok': True, 'status': 'PASS', 'families': results, 'intent': language,
            'unseen': witness, 'counterfactuals': deltas, 'conflicts': conflicts,
            'autonomy_scope': 'Nominal monitoring only, 20 ms awake per 10 s. Excludes blackout and alarm events. '
                              'Not a runtime measurement of the continuously listening firmware.'}
