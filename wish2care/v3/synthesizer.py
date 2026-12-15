"""Compile a care graph into a costed set of ESP32 nodes with Z3/MaxSMT."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any

from ..smt_optimizer import CHANGEOVER_CENTS
from ..z3_architect import (
    ADC1_VALID_GPIOS, ESP32_WROOM_GPIO_SYMBOL_PINS, FLASH_SPI_GPIOS,
    INPUT_ONLY_GPIOS, RTC_WAKE_SAFE_GPIOS, STRAPPING_GPIOS, UART0_CONSOLE_GPIOS,
)
from .contracts import PassiveTransducer
from .intent import CareIntentContract, compile_intent
from .modules import PartCandidate, PinRequest, TypedModuleBlock, module_by_name

try:
    import z3
except ImportError:  # Permit intent validation on machines without the dev toolchain.
    z3 = None


class SolvedFamilyIR(dict):
    """Wire representation shared by the CLI, quote verifier and firmware generator."""

    def to_dict(self) -> dict:
        return dict(self)


_FABRICATION_FEN = 3000
_USABLE_UAH = 3000 * 800  # 3000 mAh cell, 80% usable capacity
_HEARTBEAT_MS = 10_000
_AWAKE_MS = 20
_PADS = {gpio: int(pad) for gpio, pad in ESP32_WROOM_GPIO_SYMBOL_PINS.items()
         if gpio not in FLASH_SPI_GPIOS | STRAPPING_GPIOS | UART0_CONSOLE_GPIOS}
_FUNCTIONS = {
    'night_light': ('NightLight',), 'supervised_loop': ('SupervisedLoop',),
    'environment': ('EnvironmentalI2C',), 'water_leak': ('WaterSense',),
    'door_contact': ('DoorContact',), 'radar_presence': ('RadarPresence',),
    'appliance_ct': ('DualRangeCT',),
    'human_ack': ('HumanAck',), 'alert': ('AlertOutput', 'AlertOutput:indicator'),
    'vibration': ('AlertOutput:vibration',),
}
_ENDPOINT = {'ESP-NOW': 'WirelessEndpoint', 'RS-485': 'RS485Endpoint'}


def _rmb(fen: int) -> float:
    # All arithmetic and comparisons use integers. JSON numbers are display fields.
    return float(Decimal(fen).scaleb(-2))


def _unit(total: int, quantity: int) -> int:
    return (total + quantity - 1) // quantity


def _quote(bom: list[dict], boards: int, quantity: int, skus: list[str]) -> dict:
    fabrication = boards * _FABRICATION_FEN
    setup = len(skus) * CHANGEOVER_CENTS
    single = sum(row['quantity'] * row['unit_fen'] for row in bom)
    batch = sum(row['quantity'] * row['batch10_fen'] for row in bom)
    first = single + fabrication + setup
    ten = (batch + fabrication) * 10 + setup
    order = ((batch if quantity >= 10 else single) + fabrication) * quantity + setup
    unit = _unit(order, quantity)
    return {
        'currency': 'CNY', 'estimate': True, 'batch10_estimate': True,
        'basis': 'Per family. 1–9 use unit_fen, >=10 use batch10_fen. Available CNY offers scaled by '
                 'JLCPCB 10:1 USD tier ratios, otherwise flat engineering allowances. Excludes off-board '
                 'loads, battery cells, shipping and taxes. Unit estimates round up to whole fen. '
                 'Fitted quantities only. Excludes minimum-order surplus and does not guarantee availability.',
        'order_quantity': quantity, 'order_total_fen': order, 'order_unit_fen': unit,
        'order_unit_rmb': _rmb(unit), 'extended_skus': skus,
        'changeovers': [{'lcsc_id': sku, 'fee_fen': CHANGEOVER_CENTS} for sku in skus],
        'changeover_fen': setup, 'fabrication_per_board_fen': _FABRICATION_FEN,
        'fabrication_fen': fabrication, 'bom_unit_fen': single, 'bom_unit_rmb': _rmb(single),
        'bom_batch10_unit_fen': batch, 'pcba_batch10_total_fen': ten,
        'pcba_batch10_unit_fen': _unit(ten, 10), 'pcba_batch10_unit_rmb': _rmb(_unit(ten, 10)),
        'pcba_first_article_fen': first, 'pcba_first_article_rmb': _rmb(first),
    }


def _domain(pin: PinRequest) -> list[int]:
    def rank(gpio: int) -> tuple[bool, bool, int]:
        pad = _PADS[gpio]
        side = 'left' if pad <= 14 else 'bottom' if pad <= 24 else 'right'
        return side != pin.preferred_side, gpio in ADC1_VALID_GPIOS and gpio not in INPUT_ONLY_GPIOS, pad

    return sorted((gpio for gpio in _PADS if (not pin.adc1 or gpio in ADC1_VALID_GPIOS)
                   and (not pin.rtc or gpio in RTC_WAKE_SAFE_GPIOS)
                   and (pin.direction == 'in' or gpio not in INPUT_ONLY_GPIOS)), key=rank)


@dataclass
class _Instance:
    key: str
    variant: str
    block: TypedModuleBlock
    enabled: Any
    req_id: str | None
    choices: list[tuple[PartCandidate, Any]] = field(default_factory=list)
    pins: dict[str, Any] = field(default_factory=dict)
    timers: list[tuple[Any, Any, int]] = field(default_factory=list)


class _Family:
    def __init__(self, intent: CareIntentContract):
        self.intent = intent
        self.rules = defaultdict(list)
        self.preference = []
        self.placement_cost = []
        self.optional_channels = {}
        self.board = {zone: z3.Bool(f'board_{zone}') for zone in sorted(intent.zones)}
        self.modules = {zone: [] for zone in self.board}
        self.links = {}
        self.departures = {r.zone for r in intent.requirements if r.capability == 'away_confirmation'}
        self.extended = defaultdict(list)
        self.material = []
        self.power = {}
        self.reserved = defaultdict(list)
        self._place()
        self._connect()
        for zone, enabled in self.board.items():
            self._supply(zone, enabled)
            self._resources(zone)
        self.rules['protocol_node_capacity'].append(z3.Sum([z3.If(b, 1, 0) for b in self.board.values()]) <= 6)
        self.skus = {sku: z3.Bool(f'shared_{sku}') for sku in self.extended}
        for sku, used in self.skus.items():
            self.rules['extended_sku_union'].append(used == z3.Or(self.extended[sku]))
        costs = self.material + [z3.If(b, _FABRICATION_FEN, 0) for b in self.board.values()]
        setup = sum(z3.If(used, CHANGEOVER_CENTS, 0) for used in self.skus.values())
        self.total = z3.Sum(costs) * intent.order_quantity + setup

    def _part(self, part: PartCandidate, fitted) -> None:
        if not part.quantity:
            return
        if not part.lcsc_id or part.library_class not in ('Basic Part', 'Extended Part'):
            raise ValueError(f'Unclassified BOM part: {part.catalog_id}')
        if part.library_class == 'Extended Part':
            self.extended[part.lcsc_id].append(fitted)
        price = part.batch10_fen if self.intent.order_quantity >= 10 else part.unit_fen
        self.material.append(z3.If(fitted, price * part.quantity, 0))

    def _add(self, zone: str, function: str, enabled, req_id: str | None = None) -> None:
        name, _, variant = function.partition(':')
        block = module_by_name(name, variant or None)
        count = 1 + sum(m.block.name == name and m.variant == variant for m in self.modules[zone])
        key = f'{zone}_{function.replace(":", "_")}_{count}'
        instance = _Instance(key, variant, block, enabled, req_id)
        self.modules[zone].append(instance)
        for part in block.candidates:
            selected = z3.Bool(f'part_{key}_{part.catalog_id}')
            instance.choices.append((part, selected))
            if part.transducer and isinstance(part.transducer, PassiveTransducer) != self.intent.passive_buzzer_required:
                self.rules['acoustic_drive_mode'].append(z3.Not(selected))
            self._part(part, selected)
        self.rules['part_selection'].append(z3.Sum([z3.If(p, 1, 0) for _, p in instance.choices]) == z3.If(enabled, 1, 0))
        for part in block.support_parts:
            self._part(part, enabled)

    def _place(self) -> None:
        # Sensors and user interfaces must be installed at their requested site.
        # A guide light without a site can share any local battery-backed supply.
        jobs = []
        responses = set()
        for req in self.intent.requirements:
            if req.capability != 'away_confirmation':
                for function in _FUNCTIONS[req.capability]:
                    jobs.append((function, (req.zone,), req.req_id))
            if req.zone != req.response_zone:
                responses.add(req.response_zone)
        explicit = {(fn, sites[0]) for fn, sites, _ in jobs}
        # A departure gesture uses the local button. Only the explicitly requested
        # entryway sequence can also use a door contact plus valid radar vacancy.
        for req in self.intent.requirements:
            if req.capability == 'away_confirmation':
                functions = ('DoorContact', 'RadarPresence', 'HumanAck') if req.zone == 'entryway' else ('HumanAck',)
                for function in functions:
                    if (function, req.zone) not in explicit:
                        jobs.append((function, (req.zone,), req.req_id))
                        explicit.add((function, req.zone))
        for zone in sorted(responses):
            if ('AlertOutput', zone) not in explicit:
                jobs.extend((fn, (zone,), None) for fn in _FUNCTIONS['alert'])
        for zone in sorted({r.response_zone for r in self.intent.requirements if r.confirmation != 'none'}):
            if ('HumanAck', zone) not in explicit:
                jobs.append(('HumanAck', (zone,), None))
        if self.intent.blackout_guide_required and not any(fn == 'NightLight' for fn, _, _ in jobs):
            # For equal-cost solutions prefer illuminating the acknowledgement
            # point, then a non-wet zone in stable installation order.
            sites = sorted(self.board, key=lambda z: (('HumanAck', z) not in explicit, z == 'bathroom', z))
            jobs.append(('NightLight', tuple(sites), None))
        placements = defaultdict(list)
        channels = defaultdict(list)
        for index, (function, sites, req_id) in enumerate(jobs):
            options = []
            for priority, site in enumerate(sites):
                assigned = z3.Bool(f'place_{index}_{site}')
                if priority:
                    self.placement_cost.append(z3.If(assigned, priority, 0))
                self._add(site, function, assigned, req_id)
                options.append((assigned, 1))
                placements[site].append(assigned)
            # Keep the first channel mandatory even for a diagnostic quote.
            # Additional channels can be omitted only when pricing a relaxation.
            if function in ('SupervisedLoop', 'DualRangeCT'):
                site, = sites
                assigned, _ = options[0]
                group = channels[function, site]
                group.append(assigned)
                if len(group) > 1:
                    constraint = f'required_channel:{site}:{function}:{len(group)}'
                    self.rules['channel_order'].append(z3.Implies(assigned, group[-2]))
                    self.rules[constraint].append(assigned)
                    self.optional_channels[constraint] = assigned
                    continue
            self.rules['required_modules'].append(z3.PbEq(options, 1))
        for zone, enabled in self.board.items():
            occupied = z3.Or(placements[zone]) if placements[zone] else self.intent.adc1_channels_min > 0
            self.rules['installation_zones'].append(enabled == occupied)

    def _connect(self) -> None:
        # Include a heartbeat path even between otherwise independent local requests.
        root = 'bedside' if 'bedside' in self.board else next(iter(self.board))
        edges = {(zone, root) for zone in self.board if zone != root}
        for req in self.intent.requirements:
            pair = (req.zone, req.response_zone)
            if pair[0] != pair[1] and pair[::-1] not in edges:
                edges.add(pair)
        # Frames are not forwarded by the responder. Each load monitor must
        # hear the original occupancy observations and their own heartbeat leases.
        observers = sorted(site for site, modules in self.modules.items()
                           if any(m.block.name in ('RadarPresence', 'HumanAck') for m in modules))
        consumers = {r.zone for r in self.intent.requirements if r.capability == 'appliance_ct'} | self.departures
        for site in sorted(consumers):
            for observer in observers:
                if site != observer and (site, observer) not in edges:
                    edges.add((observer, site))
        wired = []
        for source, target in sorted(edges):
            radio = z3.Bool(f'radio_{source}_{target}')
            bus = z3.Bool(f'bus_{source}_{target}')
            self.links[source, target, 'ESP-NOW'] = radio
            self.links[source, target, 'RS-485'] = bus
            live = z3.And(self.board[source], self.board[target])
            self.rules['response_path'].append(z3.Or(radio, bus) == live)
            if not self.intent.allow_wired_rs485 or 'bathroom' in (source, target):
                self.rules['isolated_wireless'].append(z3.Not(bus))
            if self.intent.redundant_links_required:
                self.rules['dual_transport'].append(radio == live)
            else:
                self.rules['single_transport'].append(z3.Not(z3.And(radio, bus)))
            if self.intent.prefer_wireless:
                self.preference.append(radio)
            wired.append(bus)
        # Each RS-485 block terminates a cable. A point-to-point link has two ends.
        if wired:
            self.rules['two_bus_terminations'].append(z3.Sum([z3.If(w, 1, 0) for w in wired]) <= 1)
        if self.intent.redundant_links_required:
            self.rules['dual_transport'].append(z3.Or(wired))
            if 'whole_home' in self.board and 'bedside' in self.board:
                self.rules['dual_transport'].append(self.links['whole_home', 'bedside', 'RS-485'])
        for zone in self.board:
            for protocol, endpoint in _ENDPOINT.items():
                paths = [v for (s, t, p), v in self.links.items() if zone in (s, t) and p == protocol]
                if paths:
                    self._add(zone, endpoint, z3.Or(paths))

    def _supply(self, zone: str, enabled) -> None:
        battery_only = zone == 'bathroom'
        for block in ('BatterySupply', 'LowDropoutRail', 'ESP32Controller'):
            self._add(zone, block, enabled)
        if not battery_only:
            for block in ('PowerInputUSB', 'PowerORing'):
                self._add(zone, block, enabled)
        loads, idle = [], []
        usb = None
        for m in self.modules[zone]:
            spec = m.block.electrical
            if m.block.name == 'LowDropoutRail':
                rail = m
            if m.block.name == 'PowerInputUSB':
                usb = dict(m.block.physical.parameters)
            if m.block.name == 'ESP32Controller':
                run_ma = dict(m.block.physical.parameters)['run_ma']
            if battery_only and m.block.name == 'NightLight' and self.intent.blackout_guide_required:
                self.rules['blackout_vbus_sense'].append(z3.Not(m.enabled))
            idle.append(z3.If(m.enabled, spec.idle_ua, 0))
            for part, selected in m.choices:
                if part.iq_ua:
                    idle.append(z3.If(selected, part.iq_ua, 0))
                if spec.supply_net == '3V3':
                    loads.append(z3.If(selected, part.max_ma if part.transducer else spec.peak_ma, 0))
        peak = z3.Sum(loads)
        for part, selected in rail.choices:
            self.rules[f'ldo_peak_ma:{zone}'].append(z3.Implies(selected, peak <= part.max_ma))
        if usb:
            self.rules[f'usb_hold_ma:{zone}'].append(
                z3.Implies(enabled, peak + usb['aux_ma'] <= usb['hold_ma_at_40c']))
        # Nominal monitoring only, including an ESP32 wake window every heartbeat.
        avg = z3.Sum(idle) + (run_ma * 1000 * _AWAKE_MS + _HEARTBEAT_MS - 1) // _HEARTBEAT_MS
        self.power[zone] = peak, avg, usb
        if self.intent.battery_autonomy_days_min and (battery_only or 'bathroom' not in self.board):
            self.rules[f'battery_autonomy_days_min:{zone}'].append(
                z3.Implies(enabled, avg * 24 * self.intent.battery_autonomy_days_min <= _USABLE_UAH))

    def _resources(self, zone: str) -> None:
        claims, timers = defaultdict(list), []

        def choose(name, domain, enabled):
            # Bipartite matching. Disabled modules claim no pad, and each pad
            # may serve at most one function including uncommitted ADC ports.
            edges = {g: z3.Bool(f'{name}_{g}') for g in domain}
            for g, edge in edges.items():
                claims[g].append(edge)
            self.rules[f'gpio_domain:{zone}'].append(z3.Or(list(edges.values())) == enabled)
            self.rules[f'gpio_domain:{zone}'].append(z3.AtMost(*edges.values(), 1))
            return edges

        role_count = Counter()
        allocated = set()
        ordered = sorted(self.modules[zone], key=lambda module: not module.block.resources.adc1)
        for m in ordered:
            for request in m.block.resources.gpio:
                role_count[request.role] += 1
                n = role_count[request.role]
                # Match the per-node array bounds in care_v3_config_t.
                limit = {'EOLR_ADC': 6, 'CT_HI_ADC': 3, 'CT_LO_ADC': 3}.get(request.role, 1)
                if n > limit:
                    self.rules[f'firmware_capacity:{zone}:{request.role}'].append(z3.Not(m.enabled))
                role = request.role if n == 1 else f'{request.role}_{n}'
                domain = _domain(request)
                m.pins[role] = choose(f'gpio_{zone}_{role}', domain, m.enabled)
                # Prefer a distinct pad on the requested package edge. The hard
                # domain and the all-different constraint override the hints.
                hint = next((p for p in domain if p not in allocated), domain[0])
                allocated.add(hint)
                self.preference.append(z3.Implies(m.enabled, m.pins[role][hint]))
            for req in m.block.resources.ledc_timer:
                active = z3.Or([use for part, use in m.choices if req.candidate_id in (None, part.catalog_id)])
                timer = z3.Int(f'timer_{m.key}_{req.role}')
                self.rules[f'ledc_timer:{zone}'].append(z3.Implies(active, z3.And(timer >= 0, timer < 4)))
                for other, use, slot in timers:
                    if req.exclusive or other.exclusive or req.frequency_hz != other.frequency_hz:
                        self.rules[f'ledc_timer:{zone}'].append(z3.Implies(z3.And(active, use), timer != slot))
                self.preference.append(z3.Implies(active, timer == len(timers)))
                timers.append((req, active, timer))
                m.timers.append((active, timer, req.frequency_hz))
        used = z3.Sum([z3.If(m.enabled, len(m.block.resources.adc1), 0) for m in ordered])
        self.rules[f'adc1_capacity:{zone}'].append(used <= len(ADC1_VALID_GPIOS))
        minimum = self.intent.adc1_channels_min
        if minimum:
            requested = z3.Int(f'analog_capacity_{zone}')
            self.rules['adc1_channels_min'].append(requested == minimum)
            self.rules[f'adc1_capacity:{zone}'].append(z3.And(requested >= 0, requested <= len(ADC1_VALID_GPIOS)))
            for i in range(min(minimum, len(ADC1_VALID_GPIOS))):
                active = used + i < requested
                slot = choose(f'reserve_{zone}_{i}', sorted(ADC1_VALID_GPIOS), active)
                self.reserved[zone].append((active, slot))
        for edges in claims.values():
            if len(edges) > 1:
                self.rules[f'gpio_distinct:{zone}'].append(z3.AtMost(*edges, 1))

    def solve(self) -> SolvedFamilyIR:
        solver = z3.Optimize()
        for constraints in self.rules.values():
            solver.add(*constraints)
        # Minimize before applying the budget bound. This is also the exact
        # counterfactual price when no solution fits the user's budget.
        solver.minimize(self.total)
        if self.placement_cost:
            solver.minimize(z3.Sum(self.placement_cost))
        for preferred in self.preference:
            solver.add_soft(preferred)
        result = solver.check()
        if result == z3.unknown:
            raise RuntimeError(solver.reason_unknown())
        if result == z3.unsat:
            diagnostic = z3.Solver()
            for name, constraints in self.rules.items():
                diagnostic.assert_and_track(z3.And(constraints), name)
            if diagnostic.check() != z3.unsat:
                raise RuntimeError('Cannot reproduce infeasible assignment for diagnosis')
            core = sorted(map(str, diagnostic.unsat_core()))
            # Price a new optimum without the conflicting user bounds. Electrical
            # limits are never relaxed, nor is this reference returned as a design.
            relaxed = [name for name in core if name.startswith(('adc1_channels_min', 'battery_autonomy_days_min:'))]
            reference = z3.Optimize()
            for name, constraints in self.rules.items():
                if name not in relaxed and name not in self.optional_channels:
                    reference.add(*constraints)
            # Prefer the largest possible subset, then its cheapest valid design.
            if self.optional_channels:
                reference.maximize(z3.Sum([z3.If(on, 1, 0) for on in self.optional_channels.values()]))
            reference.minimize(self.total)
            cost = None
            if (relaxed or self.optional_channels) and reference.check() == z3.sat:
                trial = reference.model()
                relaxed.extend(name for name, on in self.optional_channels.items() if not z3.is_true(trial.eval(on)))
                cost = _rmb(_unit(trial.eval(self.total).as_long(), self.intent.order_quantity))
            return SolvedFamilyIR(status='unsat', exit_code=2, unsat_core=core,
                                  minimum_feasible_cost=cost, relaxed_constraints=relaxed,
                                  cost_basis='relaxed bounds only' if cost is not None else 'no physically feasible assignment')
        model = solver.model()
        minimum = model.eval(self.total).as_long()
        q = self.intent.order_quantity
        budget = int(Decimal(str(self.intent.budget_rmb_max)) * 100)
        if minimum > budget * q:
            return SolvedFamilyIR(status='unsat', exit_code=2, unsat_core=['budget_rmb_max', 'minimum_order_cost'],
                                  minimum_feasible_cost=_rmb(_unit(minimum, q)), minimum_order_fen=minimum,
                                  order_quantity=q, budget_fen=budget)
        return self._extract(model)

    def _extract(self, model) -> SolvedFamilyIR:
        def active(expr):
            return z3.is_true(model.eval(expr))

        def number(expr):
            return model.eval(expr).as_long()

        def pad(edges):
            return next(g for g, edge in edges.items() if active(edge))

        bom, boards, requests, leases = [], [], [], []
        for zone, enabled in self.board.items():
            if not active(enabled):
                continue
            modules, pins, firmware = [], {}, []
            for m in self.modules[zone]:
                if not active(m.enabled):
                    continue
                part = next(p for p, selected in m.choices if active(selected))
                gpio = {name: pad(edges) for name, edges in m.pins.items()}
                pins.update(gpio)
                timer, frequency = next(((number(t), hz) for on, t, hz in m.timers if active(on)), (None, None))
                request = {'board_id': zone, 'instance_id': m.key, 'module': m.block.name,
                           'plugin': m.block.firmware.plugin, 'variant': m.variant or 'default',
                           'candidate': part.catalog_id, 'gpio': gpio, 'i2c_addr': part.i2c_addr,
                           'ledc_timer': timer, 'frequency_hz': frequency}
                if m.block.name == 'RadarPresence':
                    request['warmup_ms'] = dict(m.block.physical.parameters)['warmup_ms']
                modules.append({**request, 'req_id': m.req_id, 'candidate_name': part.name, 'lcsc_id': part.lcsc_id})
                firmware.append(request)
                for item in (part, *m.block.support_parts):
                    if item.quantity:
                        bom.append({'board_id': zone, 'instance_id': m.key, 'catalog_id': item.catalog_id,
                                    'lcsc_id': item.lcsc_id, 'library_class': item.library_class,
                                    'quantity': item.quantity, 'unit_fen': item.unit_fen, 'batch10_fen': item.batch10_fen})
            peak, average, usb = self.power[zone]
            peak_ma, average_ua = number(peak), number(average)
            node = len(boards) + 1
            boards.append({'board_id': zone, 'node_id': node, 'zone': zone, 'modules': modules,
                           'gpio': pins, 'firmware_requests': firmware, 'battery_only': usb is None,
                           'usb_input_peak_ma': peak_ma + usb['aux_ma'] if usb else None,
                           'usb_hold_ma_at_40c': usb['hold_ma_at_40c'] if usb else None,
                           'entryway_confirmation': zone == 'entryway' and zone in self.departures,
                           'reserved_gpio': sorted(pad(edges) for use, edges in self.reserved[zone] if active(use)),
                           'peak_ma': peak_ma, 'average_ua': average_ua,
                           'estimated_autonomy_days': _USABLE_UAH // (24 * average_ua)})
            requests.extend(firmware)
            leases.append({'node_id': node, 'board_id': zone, 'heartbeat_ms': _HEARTBEAT_MS,
                           'lease_ms': 30_000, 'recovery_frames': 2})
        links = [{'source': s, 'target': t, 'protocol': p} for (s, t, p), v in self.links.items() if active(v)]
        skus = sorted(sku for sku, used in self.skus.items() if active(used))
        quote = _quote(bom, len(boards), self.intent.order_quantity, skus)
        if quote['order_total_fen'] != number(self.total):
            raise ValueError('Selected BOM and optimized purchase cost disagree')
        return SolvedFamilyIR(status='sat', exit_code=0, solver='z3.Optimize', topology=f'T{len(boards)}',
                              boards=boards, links=links, protocol_version=3, heartbeat_leases=leases,
                              bom=bom, pricing=quote, firmware_requests=requests,
                              battery_estimate={'capacity_mah': 3000, 'usable_percent': 80,
                                                'awake_ms_per_heartbeat': _AWAKE_MS,
                                                'scope': 'Nominal duty-cycle estimate only. Excludes alarms and blackouts. '
                                                         'The continuously listening firmware has no measured lifetime.'})


def synthesize_family(intent_or_text: CareIntentContract | str | dict) -> SolvedFamilyIR:
    """Compile one validated intent. Labels are never an input to the optimizer."""
    intent = intent_or_text if isinstance(intent_or_text, CareIntentContract) else compile_intent(intent_or_text)
    if intent.status != 'ok':
        return SolvedFamilyIR(status=intent.status, exit_code=intent.exit_code, reason=intent.reason)
    if z3 is None:
        raise RuntimeError('V3 synthesis requires z3-solver from the dev toolchain')
    return _Family(intent).solve()


def synthesize_qualification() -> dict:
    """Exercise public Chinese wishes and deltas through the same production path."""
    from .benchmarks import BENCHMARK_TEXTS

    intents = {key: compile_intent(text) for key, text in BENCHMARK_TEXTS.items()}
    families = {key: synthesize_family(intent) for key, intent in intents.items()}
    texts = {'T1_second_loop': BENCHMARK_TEXTS['T1'] + '增加第二路拉绳。',
             'T2_no_vibration': BENCHMARK_TEXTS['T2'].replace('振动提醒', '')}
    variants = {key: synthesize_family(text) for key, text in texts.items()}
    conflicts = {
        'budget': synthesize_family(replace(intents['T1'], budget_rmb_max=50)),
        'adc1': synthesize_family('单板床头8路ADC1模拟通道'),
        'autonomy': synthesize_family(replace(intents['T2'], battery_autonomy_days_min=5000)),
    }
    ok = all(ir['status'] == 'sat' and len(ir['boards']) == count
             for count, ir in enumerate(families.values(), 1))
    ok = ok and all(ir['status'] == 'unsat' and ir['unsat_core'] for ir in conflicts.values())
    ok = ok and families['T1']['pricing']['pcba_batch10_unit_fen'] <= 16000
    ok = ok and {l['protocol'] for l in families['T2']['links']} == {'ESP-NOW'}
    ok = ok and not ({'C8963', 'C22787', 'C128989'} & {row['lcsc_id'] for row in families['T2']['bom']})
    ok = ok and len(families['T4']['heartbeat_leases']) == 4
    for name, pin, direction in [('T1_second_loop', 'EOLR_ADC_2', 1), ('T2_no_vibration', 'VIB_DRIVE', -1)]:
        base, changed = families[name[:2]], variants[name]
        if not ok or changed['status'] != 'sat':
            ok = False
            break
        old, new = (base, changed) if direction == 1 else (changed, base)
        added = [r for r in new['firmware_requests'] if pin in r['gpio']]
        ok = len(added) == 1 and len(new['firmware_requests']) == len(old['firmware_requests']) + 1
        ok = ok and not any(pin in r['gpio'] for r in old['firmware_requests'])
        ok = ok and any(row['instance_id'] == added[0]['instance_id'] for row in new['bom'])
    return {'ok': ok, 'families': families, 'counterfactuals': variants,
            'counterfactual_texts': texts, 'conflicts': conflicts}
