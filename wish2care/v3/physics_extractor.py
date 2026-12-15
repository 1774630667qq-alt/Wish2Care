"""Bind saved PCB devices and solved copper to the analogue model ports."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
import re

from .copper import extract_copper
from .modules import module_by_name
from .native import NativeBoard, _documents, board_from_documents
from .physical_parts import resolve_parts

_PCB = Path(__file__).resolve().parents[2] / 'designs/staging/care_mesh_pro_v2/pcb'


def board_path(n: int) -> Path:
    return _PCB / f'PCB{n}.epcb2'


class Blocked(ValueError):
    def __init__(self, reason: str, **detail):
        super().__init__(reason, detail)
        self.reason = reason
        self.detail = detail


@dataclass
class Circuit:
    path: Path
    board: NativeBoard
    parts: dict[str, dict]
    copper: list[dict]
    _series: dict[tuple[str, str], float] = field(init=False, default_factory=dict)

    def __post_init__(self):
        # A footprint can have several electrically parallel lands with one
        # printed number (USB shell). Check each contact before reducing them.
        counts = Counter(r['net'] for r in self.board.pad_net_records.values())
        contacts = defaultdict(list)
        for row in self.copper:
            if row['net'] and counts[row['net']] > 1 and row['ohm'] is None:
                raise Blocked('open_net', board=self.path.name, ref=row['ref'], pin=row['pin'], net=row['net'])
            if row['ohm'] is not None:
                contacts[row['ref'], row['pin']].append(row['ohm'])
        for key, values in contacts.items():
            self._series[key] = (values[0] if len(values) == 1 else
                                 0.0 if 0 in values else 1 / fsum(1 / r for r in values))

    def match(self, kind: str, pins: dict[str, str]) -> list[dict]:
        return [p for p in self.parts.values() if p['kind'] == kind and pins.items() <= p['pin_nets'].items()]

    def one(self, kind: str, pins: dict[str, str]) -> dict:
        parts = self.match(kind, pins)
        if len(parts) != 1:
            raise Blocked('unresolved_port', kind=kind, pins=pins, matches=len(parts), board=self.path.name)
        return parts[0]

    def _across(self, kind, a, b):
        return self.match(kind, {'1': a, '2': b}) + self.match(kind, {'1': b, '2': a})

    def between(self, kind: str, a: str, b: str) -> dict:
        parts = self._across(kind, a, b)
        if len(parts) != 1:
            raise Blocked('unresolved_branch', board=self.path.name, kind=kind, nets=[a, b], matches=len(parts))
        return parts[0]

    @staticmethod
    def node(part: dict, pin: str) -> str:
        return part['pin_nets'][pin]

    def r(self, part: dict, pin: str) -> float:
        value = self._series.get((part['ref'], pin))
        if value is None or not self.node(part, pin):
            raise Blocked('open_net', ref=part['ref'], pin=pin, net=self.node(part, pin), board=self.path.name)
        return value

    def resistance(self, a: str, b: str) -> float:
        part = self.between('R', a, b)
        return part['value_si'] + self.r(part, '1') + self.r(part, '2')

    def capacitance(self, net: str) -> float:
        caps = self._across('C', net, 'GND')
        if not caps:
            raise Blocked('missing_reservoir', board=self.path.name, net=net)
        return fsum(p['value_si'] for p in caps)

    def electrical_digest(self) -> str:
        """Exclude labels, provenance text and record order from the physical comparison."""
        devices = sorted((p['id'], p['lcsc_id'], p['kind'], p['value_si'], sorted(p['pin_nets'].items()))
                         for p in self.parts.values())
        routes = sorted((self.parts[ref]['id'], pin, value) for (ref, pin), value in self._series.items())
        return sha256(json.dumps([devices, routes], allow_nan=False).encode()).hexdigest()

    def instances(self) -> list[dict]:
        """Map physical ports, including repeated loop instances, back to M1 module types."""
        nets = {pad['net'] for pad in self.board.pad_net_records.values() if pad['net']}
        instances = []
        for signal, module in (('VBUS', 'PowerInputUSB'), ('VBAT', 'BatterySupply'), ('OR_GATE', 'PowerORing'),
                               ('3V3', 'LowDropoutRail'), ('NIGHT_LIGHT_LOW', 'NightLight'),
                               ('BUZZER_LOW', 'AlertOutput'), ('MMWAVE_PWR_GATE', 'RadarPresence'),
                               ('EN', 'ESP32Controller'), ('I2C_SDA', 'EnvironmentalI2C'),
                               ('WATER_ADC', 'WaterSense'), ('DOOR_CONTACT', 'DoorContact'),
                               ('RS485_A', 'RS485Endpoint'), ('ACK_BTN', 'HumanAck')):
            if signal in nets:
                instances.append((module, None, {}))
        for signal, variant in (('VIB_LOW', 'vibration'), ('LED_ANODE', 'indicator')):
            if signal in nets:
                instances.append(('AlertOutput', variant, {}))
        for net in sorted(nets):
            # Frozen R6 uses EOLR1_ADC. M3 suffixes all local nets of a
            # repeated module and leaves shared rails untouched.
            if re.fullmatch(r'EOLR(?:\d+_ADC|_ADC(?:_\d+)?)', net):
                instances.append(('SupervisedLoop', None, {'EOLR_ADC': net}))
            elif re.fullmatch(r'CT_SENSE(?:_\d+)?', net):
                suffix = net.removeprefix('CT_SENSE')
                aliases = {p: p + suffix for p in module_by_name('DualRangeCT').physical.pins
                           if p not in ('3V3', 'GND')}
                instances.append(('DualRangeCT', None, aliases))
        result = []
        for name, variant, aliases in instances:
            model = module_by_name(name, variant).physical
            if name == 'LowDropoutRail':
                aliases['VIN'] = self.node(self.one('LDO', {'5': '3V3'}), '1')
            if 'VBUS_PROT' not in nets and 'VBUS' in nets:
                aliases['VBUS_PROT'] = 'VBUS'
            ports = {port: aliases.get(port, port) for port in model.pins}
            # Missing ports stay visible. In particular the frozen Wet board
            # predates the M1 high-side radar switch.
            result.append({'module': name, 'model': model.subcircuit,
                           'ports': {p: net if net in nets else None for p, net in ports.items()}})
        return result

    def report(self) -> dict:
        return {'file': self.path.name, 'pcb_uuid': self.board.pcb_uuid, 'board_uuid': self.board.board_uuid,
                'source_sha256': sha256(self.path.read_bytes()).hexdigest(), 'electrical_sha256': self.electrical_digest(),
                'instances': self.instances(), 'parts': self.parts, 'copper': self.copper}


def extract(path: Path) -> Circuit:
    path = Path(path)
    try:
        documents = _documents(path)
        board = board_from_documents(documents)
    except KeyError as exc:
        field_name = str(exc.args[0])
        if re.fullmatch(r'C\d+', field_name):
            raise Blocked('unknown_part_parameter', board=path.name, lcsc_id=field_name) from exc
        raise Blocked('missing_native_binding', board=path.name, field=field_name) from exc
    except ValueError as exc:
        raise Blocked('invalid_native_board', board=path.name, error=str(exc)) from exc
    try:
        parts = resolve_parts(documents, board)
    except (KeyError, ValueError) as exc:
        raise Blocked('unknown_part_parameter', board=path.name, error=str(exc)) from exc
    try:
        copper = extract_copper(documents, board)
    except (KeyError, ValueError) as exc:
        raise Blocked('invalid_native_copper', board=path.name, error=str(exc)) from exc
    return Circuit(path, board, parts, copper)
