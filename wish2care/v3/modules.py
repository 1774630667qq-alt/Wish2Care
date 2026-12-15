"""Board-independent M1 module contracts. All pin numbers are local to a part.

The elib snapshot identifies the fitted component, never a load on the far end of
its cable. Prices are PCBA planning estimates in fen, excluding external loads.
"""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from functools import cache
from math import ceil
from pathlib import Path
import sqlite3
from typing import Literal

from ..catalog import CATALOG
from .contracts import (
    ActiveBuzzer, ConnectorContract, ExternalLoadContract, PassiveTransducer,
    RADAR_PROFILE_RD_03L_V2, power_qualification,
)

PinMap = tuple[tuple[str, str | None], ...]
Acoustic = ActiveBuzzer | PassiveTransducer


@dataclass(frozen=True)
class PartCandidate:
    catalog_id: str
    name: str
    lcsc_id: str
    library_class: str
    symbol_uuid: str
    unit_fen: int
    batch10_fen: int
    # One map per placement. None denotes a deliberate NC. The radio shares
    # the controller's silicon and therefore has no additional placement.
    pin_maps: tuple[PinMap, ...]
    iq_ua: int = 0
    v_dropout_mv: int = 0
    max_ma: int = 0
    i2c_addr: str | None = None
    transducer: Acoustic | None = None

    @property
    def quantity(self) -> int:
        return len(self.pin_maps)


@dataclass(frozen=True)
class ElectricalContract:
    supply_net: str
    voltage_v: tuple[float, float]
    peak_ma: int
    idle_ua: int = 0  # excludes the selected candidate's quiescent current
    connector: ConnectorContract | None = None
    external_load: ExternalLoadContract | None = None


@dataclass(frozen=True)
class PinRequest:
    role: str
    direction: Literal['in', 'out', 'inout']
    preferred_side: Literal['left', 'right', 'bottom']
    adc1: bool = False
    rtc: bool = False


@dataclass(frozen=True)
class TimerRequest:
    role: str
    frequency_hz: int
    exclusive: bool
    candidate_id: str | None = None


@dataclass(frozen=True)
class ResourceContract:
    gpio: tuple[PinRequest, ...] = ()
    ledc_timer: tuple[TimerRequest, ...] = ()

    @property
    def adc1(self) -> tuple[str, ...]:
        return tuple(pin.role for pin in self.gpio if pin.adc1)

    @property
    def rtc(self) -> tuple[str, ...]:
        return tuple(pin.role for pin in self.gpio if pin.rtc)


@dataclass(frozen=True)
class SchematicMotif:
    ports: tuple[str, ...]
    topology: str


@dataclass(frozen=True)
class PlacementMacro:
    width_mm: float
    height_mm: float
    edge_affinity: Literal['required', 'preferred', 'interior', 'shared']
    constraint: str


@dataclass(frozen=True)
class PhysicalModel:
    subcircuit: str
    pins: tuple[str, ...]
    parameters: tuple[tuple[str, int | float], ...]


@dataclass(frozen=True)
class FirmwareBinding:
    plugin: str
    roles: tuple[str, ...]


@dataclass(frozen=True)
class BehaviorContract:
    event: str
    deadline_ms: int
    failure_action: str


@dataclass(frozen=True)
class EvidenceBinding:
    library: str
    lcsc_ids: tuple[str, ...]
    datasheets: tuple[str, ...]
    conductor_pitch_mm: float | None = None
    conductor_span_mm: float | None = None


@dataclass(frozen=True)
class TypedModuleBlock:
    name: str
    electrical: ElectricalContract
    resources: ResourceContract
    schematic: SchematicMotif
    placement: PlacementMacro
    physical: PhysicalModel
    firmware: FirmwareBinding
    behavior: BehaviorContract
    evidence: EvidenceBinding
    candidates: tuple[PartCandidate, ...]
    support_parts: tuple[PartCandidate, ...]


# Supplier Part, JLCPCB Part Class and Symbol from lceda-std.elib. Basic and
# Extended are stored independently of CATALOG so a class change is detectable.
# Prices are estimates. For SKUs with observations in v3_elib, round the CNY
# offer to fen and scale the batch price by the observed JLCPCB 10:1 tier ratio.
# Other SKUs use flat engineering allowances, not claims of supplier discounts.
_BASIC = 'Basic Part'
_EXTENDED = 'Extended Part'
_ELIB = {
    'usb_c_16p': ('C167321', _EXTENDED, '28739bea55514fad96138eb57ea66cdf', 400, 400),
    'cc_pulldown_5k1': ('C23186', _BASIC, 'ab4a1b05c63347fc877e30d15b95594f', 20, 20),
    'pptc_1a_0805': ('C80270', _EXTENDED, '15abeddebaf9422387753b64b11103e2', 200, 200),
    'tvs_5v_smaj': ('C113952', _EXTENDED, 'ac2ffb199f254bedb4f72d37b706fee3', 200, 200),
    'diode_ss14': ('C2480', _BASIC, 'fe4bb320b63a4d09b3da58d7bae77ffc', 20, 20),
    'pmos_ao3401a': ('C15127', _BASIC, '5dd29e81c437482086302824ba98b5a2', 20, 20),
    'nmos_ao3400a': ('C20917', _BASIC, '797c499756fa423ab81653205133cd20', 20, 20),
    'ldo_me6211_3v3': ('C82942', _EXTENDED, '38bf8e5da42e471d898f49106cc1efc1', 17, 17),
    'ldo_tlv75733_1a': ('C485517', _EXTENDED, 'a768b8bd0e5c49d288901c2a47f3f6cb', 64, 64),
    'mcu_esp32_wroom_32u': ('C328062', _EXTENDED, '12ff1dd6b59848478cd90f6abf60c638', 2400, 2400),
    'temp_hum_sht30': ('C77361', _EXTENDED, '9c7a485831714821b0e033d23f6f15d4', 1014, 859),
    'temp_hum_hdc1080': ('C82227', _EXTENDED, '74797be532144dca96c3c6a245040126', 1200, 1056),
    'conn_xh_2p_250': ('C64520', _EXTENDED, '4b008009507040acac4b695d3c75ac3d', 20, 20),
    'conn_xh_3p_250': ('C161860', _EXTENDED, '2450627a323f4dd3a4d29ee19258ceaf', 124, 124),
    'conn_xh_4p_250': ('C161861', _EXTENDED, 'b4909ab2fbda46e0b7fac7181f036a3c', 120, 96),
    'conn_xh_5p': ('C146128', _EXTENDED, 'ae2fe447e8c1476993bc7488ea2d93ab', 200, 200),
    'jack_ct_3p5mm': ('C128989', _EXTENDED, '3a3277b9d0cb4dbab2217bda8b98f1ee', 200, 200),
    'opamp_mcp6002': ('C7377', _BASIC, '016abd12419d4cee9c6143223b453b14', 20, 20),
    'rs485_sp3485': ('C8963', _BASIC, '730b7cf2149b411fb2cea7a6a6100b1e', 20, 20),
    'buzzer_2k7_smd': ('C255327', _EXTENDED, 'a1193594163348968d5fb1e3dcf0fd0e', 219, 175),
    'passive_transducer_gsc8530ya_16r2700': ('C255316', _EXTENDED, '65ec10eabb9047d48c6850fa30096b39', 156, 156),
    'sw_tactile_smd': ('C318884', _BASIC, '491952e4d57b4ee4a524a485d9ced403', 20, 20),
    'led_red_0603': ('C2286', _BASIC, 'bcddfae8744546fc94f42ec3b23dc337', 20, 20),
    'diode_1n4148w': ('C81598', _BASIC, '31113b25f2704edb8624768488f4efb6', 20, 20),
    'cap_100nf_basic': ('C14663', _BASIC, '061a2c804ac94030b09af596bddca03c', 20, 20),
    'cap_22uf_basic': ('C45783', _BASIC, 'a945ad0780e84529829fad9eef7941b6', 20, 20),
    'res_100_basic': ('C22775', _BASIC, '22d0f9a0d19246ba9a49e0617e0d8ef8', 20, 20),
    'res_120_basic': ('C22787', _BASIC, '3cb2eb9a89be4a82ae6e965e86474152', 20, 20),
    'res_330_basic': ('C23138', _BASIC, 'b8ed8a4d59234346bac01338f86c8e69', 20, 20),
    'res_1k_basic': ('C21190', _BASIC, '25bf754adc304483add0d0d9357319e3', 20, 20),
    'res_3k3_basic': ('C22978', _BASIC, '276a3a6e82514ef6a6b27e79c92baec0', 20, 20),
    'res_4k7_basic': ('C23162', _BASIC, 'f0d0fbaf53fd47efac1bc2b7375ab3ea', 20, 20),
    'res_10k_basic': ('C25804', _BASIC, 'e23085a8f904493eb2ce369cbc1b267c', 20, 20),
    'res_15k_basic': ('C22809', _BASIC, '64fc0a66bc9041ec8355d4694ba5a67e', 20, 20),
    'res_22k_basic': ('C31850', _BASIC, 'a5506dfc5fc94f838c2bbe21b0bce8f9', 20, 20),
    'res_100k_basic': ('C25803', _BASIC, '6d3562bdc96243ae97feaf073d2c8f4e', 20, 20),
}

# Only the five-wire Rd-03L_V2 harness mates at 100 mil. Keep the new
# identifiers distinct from the 2.54 mm parts in the frozen V2 catalog.
_XH = {
    2: ('conn_xh_2p_250', 'XH-2PWB', 2.50),
    3: ('conn_xh_3p_250', 'S3B-XH-SM4-TB(LF)(SN)', 2.50),
    4: ('conn_xh_4p_250', 'S4B-XH-SM4-TB(LF)(SN)', 2.50),
    5: ('conn_xh_5p', 'XH-5P立贴', 2.54),
}


def _pins(*nets: str | None) -> PinMap:
    return tuple((str(i), net) for i, net in enumerate(nets, 1))


def _part(key: str, *maps: PinMap, iq_ua: int = 0, max_ma: int = 0,
          v_dropout_mv: int = 0, transducer: Acoustic | None = None, name: str | None = None) -> PartCandidate:
    sku, library_class, symbol, single, batch = _ELIB[key]
    if transducer:
        name = transducer.part_number
    if name is None:
        name = CATALOG[key]['name']
    record = CATALOG.get(key, {})
    return PartCandidate(key, name, sku, library_class, symbol, single, batch, maps,
                         iq_ua, v_dropout_mv, max_ma,
                         record.get('i2c_addr'), transducer)


def _xh(*nets: str | None) -> PartCandidate:
    # Two additional mechanical hold-down lands are not harness conductors.
    key, name, _ = _XH[len(nets)]
    return _part(key, _pins(*nets, None, None), name=name)


def _r(value: str, *pairs: tuple[str, str]) -> PartCandidate:
    return _part(f'res_{value}_basic', *(_pins(a, b) for a, b in pairs))


def _decouple(*nets: str) -> PartCandidate:
    return _part('cap_100nf_basic', *(_pins(net, 'GND') for net in nets))


def _adc(role: str) -> PinRequest:
    return PinRequest(role, 'in', 'left', adc1=True)


def _block(name: str, electrical: ElectricalContract, resources: ResourceContract,
           topology: str, placement: PlacementMacro, physical: PhysicalModel,
           plugin: str, behavior: BehaviorContract, candidates: tuple[PartCandidate, ...],
           support: tuple[PartCandidate, ...] = (), *, sources: tuple[str, ...] = ()) -> TypedModuleBlock:
    roles = tuple(pin.role for pin in resources.gpio)
    parts = candidates + support
    xh = next((p for p in parts if p.catalog_id.startswith('conn_xh_')), None)
    pitch = span = None
    if xh:
        count = len(xh.pin_maps[0]) - 2
        pitch = _XH[count][2]
        span = (count - 1) * pitch
    evidence = EvidenceBinding('lceda-std.elib', tuple(p.lcsc_id for p in parts), sources, pitch, span)
    return TypedModuleBlock(name, electrical, resources, SchematicMotif(physical.pins, topology),
                            placement, physical, FirmwareBinding(plugin, roles), behavior,
                            evidence, candidates, support)


_LOGIC = (3.0, 3.6)
_MCU = 'mcu_esp32_wroom_32u'


def _power_blocks() -> tuple[TypedModuleBlock, ...]:
    usb = (('A1', 'GND'), ('A12', 'GND'), ('0', 'GND'), ('A4', 'VBUS'), ('A9', 'VBUS'),
           ('A5', 'CC1'), ('B5', 'CC2'), ('A6', None), ('A7', None), ('A8', None),
           ('B6', None), ('B7', None), ('B8', None))
    ldo = _pins('VIN', 'GND', 'VIN', None, '3V3')
    # GPIO assignments replace only vacant pads. The flash bus, straps, pad 32
    # and unassigned GPIOs remain explicit NCs. Pad 39 is the exposed ground.
    fixed = {1: 'GND', 2: '3V3', 3: 'EN', 15: 'GND', 34: 'RXD0', 35: 'TXD0', 38: 'GND', 39: 'GND'}
    controller = _pins(*(fixed.get(i) for i in range(1, 40)))
    return (
        _block('PowerInputUSB', ElectricalContract('VBUS', (4.75, 5.25), 0,
               connector=ConnectorContract('USB', 'VBUS', 'GND', ('CC1', 'CC2'))),
               ResourceContract((_adc('VBUS_SENSE_ADC'),)), 'USB-C sink with independent CC pulls, PPTC and TVS',
               PlacementMacro(20, 14, 'required', 'USB opening faces out, TVS beside input'),
               PhysicalModel('usb_sink', ('VBUS', 'VBUS_PROT', 'VBUS_SENSE_ADC', 'GND'),
                             # 0805L100 temperature rerating, page 2. Allow 1 mA
                             # downstream for the sense and gate dividers and LDO bias.
                             (('cc_ohm', 5100), ('sense_ratio', 0.4), ('hold_ma_at_40c', 820), ('aux_ma', 1))),
               'care_ups_blackout', BehaviorContract('VBUS loss', 25, 'request battery guide light'),
               (_part('usb_c_16p', usb),),
               (_part('cc_pulldown_5k1', _pins('CC1', 'GND'), _pins('CC2', 'GND')),
                _part('pptc_1a_0805', _pins('VBUS', 'VBUS_PROT'), name='0805L100WR'),
                # C113952 symbol cathode and footprint band are both on pad 1.
                _part('tvs_5v_smaj', _pins('VBUS_PROT', 'GND')),
                _r('15k', ('VBUS_PROT', 'VBUS_SENSE_ADC')), _r('10k', ('VBUS_SENSE_ADC', 'GND'))),
               sources=('https://atta.szlcsc.com/upload/public/pdf/source/20180709/C80270_410E408B35E1B0E1CFDE50910B5D5B9D.pdf#page=2',)),
        _block('BatterySupply', ElectricalContract('VBAT', (3.0, 4.2), 0, 21,
               ConnectorContract('CELL', 'VBAT', 'GND')), ResourceContract((_adc('BAT_ADC'),)),
               'Protected single cell and always-on divider',
               PlacementMacro(13, 11, 'required', 'keyed battery harness'),
               PhysicalModel('cell_sense', ('VBAT', 'BAT_ADC', 'GND'), (('divider_ohm', 200000), ('sense_ratio', 0.5))),
               'care_ups_blackout', BehaviorContract('low battery', 10000, 'report reserve and shed optional loads'),
               (_xh('VBAT', 'GND'),), (_r('100k', ('VBAT', 'BAT_ADC'), ('BAT_ADC', 'GND')),)),
        _block('PowerORing', ElectricalContract('VSYS', (3.0, 5.25), 0), ResourceContract(),
               'Schottky USB priority, PMOS body diode points from battery to system',
               PlacementMacro(13, 9, 'interior', 'short wide source paths'),
               PhysicalModel('usb_battery_or', ('VBUS_PROT', 'VBAT', 'VSYS', 'GND'), (('gate_pull_down_ohm', 100000),)),
               'care_ups_blackout', BehaviorContract('source transfer', 25, 'report brownout'),
               (_part('pmos_ao3401a', _pins('OR_GATE', 'VSYS', 'VBAT')),),
               (_part('diode_ss14', _pins('VSYS', 'VBUS_PROT')), _r('1k', ('VBUS_PROT', 'OR_GATE')),
                _r('100k', ('OR_GATE', 'GND')), _part('cap_22uf_basic', _pins('VSYS', 'GND')))),
        _block('LowDropoutRail', ElectricalContract('VIN', (3.0, 5.25), 0), ResourceContract(),
               'VIN binds to selected source, enable tied to input',
               PlacementMacro(11, 8, 'interior', 'adjacent ceramic input and output reservoirs'),
               PhysicalModel('ldo_dropout', ('VIN', '3V3', 'GND'), (('target_mv', 3300), ('cap_uf', 22))),
               'care_ups_blackout', BehaviorContract('dropout', 25, 'invalidate undervoltage observations'),
               # ME6211C33: typical at 200 mA. TLV75733 DBV: maximum at 1 A,
               # across the full junction temperature range. Do not extrapolate.
               (_part('ldo_me6211_3v3', ldo, iq_ua=60, max_ma=500, v_dropout_mv=260),
                _part('ldo_tlv75733_1a', ldo, iq_ua=40, max_ma=1000, v_dropout_mv=475)),
               (_part('cap_22uf_basic', _pins('VIN', 'GND'), _pins('3V3', 'GND')),),
               sources=('https://atta.szlcsc.com/upload/public/pdf/source/20170918/C82942_1505727073070976520.pdf#page=8',
                        'https://www.ti.com/lit/ds/symlink/tlv757p.pdf#page=6')),
        _block('ESP32Controller', ElectricalContract('3V3', _LOGIC, 240, 10,
               ConnectorContract('UART0', '3V3', 'GND', ('TXD0', 'RXD0'))), ResourceContract(),
               'ESP32-WROOM-32U reset RC, UART0 with 3V3 reference',
               PlacementMacro(23, 39, 'required', 'clear antenna coax exit and edge-facing UART0 header'),
               PhysicalModel('esp32_dynamic_load', ('3V3', 'EN', 'TXD0', 'RXD0', 'GND'),
                             (('run_ma', 80), ('deep_sleep_ua', 10))),
               'care_v3_node_tick', BehaviorContract('node tick', 10, 'enter failsafe on reset'),
               (_part(_MCU, controller),), (_r('10k', ('3V3', 'EN')), _decouple('EN', '3V3'),
                                           _part('cap_22uf_basic', _pins('3V3', 'GND')),
                                           _xh('3V3', 'GND', 'TXD0', 'RXD0'))),
    )


def _radar() -> TypedModuleBlock:
    load = ExternalLoadContract.radar_rd_03l_v2('RADAR')
    profile = RADAR_PROFILE_RD_03L_V2
    # OT2 is the only MCU input. Both UART wires are left unconnected. An NMOS
    # drives the high-side PMOS and the same enable switches the isolated return.
    gate = 'MMWAVE_PWR_GATE'
    return _block('RadarPresence', ElectricalContract('3V3', (3.2, 3.5),
                  ceil(profile.peak_current_ma), ceil(profile.average_current_ma_at_1hz * 1000) + 66,
                  load.connector, load),
                  ResourceContract((PinRequest('MMWAVE_OUT', 'in', 'left', rtc=True), PinRequest(gate, 'out', 'right'))),
                  'Rd-03L_V2 switched supply and return, OT2 high impedance, UART NC',
                  PlacementMacro(23, 16, 'required', '2.54 mm harness only, incompatible with 2.50 mm'),
                  PhysicalModel('radar_switched', ('3V3', gate, '3V3_RADAR_SW', 'RADAR_RETURN', 'MMWAVE_OUT', 'GND'),
                                # Five seconds is the virtual qualification guard, not a measured startup time.
                                (('sample_hz', 1), ('warmup_ms', 5000), ('average_ua', profile.average_current_ma_at_1hz * 1000))),
                  'care_occupancy_governor', BehaviorContract('presence sample', 1000, 'invalid during warmup or power loss'),
                  (_xh('3V3_RADAR_SW', 'RADAR_RETURN', None, None, 'RADAR_OUT'),),
                  (_part('pmos_ao3401a', _pins('RADAR_GATE_N', '3V3', '3V3_RADAR_SW')),
                   _part('nmos_ao3400a', _pins(gate, 'GND', 'RADAR_GATE_N'), _pins(gate, 'GND', 'RADAR_RETURN')),
                   _r('100k', ('3V3', 'RADAR_GATE_N'), (gate, 'GND')), _r('1k', ('RADAR_OUT', 'MMWAVE_OUT')),
                   _part('cap_22uf_basic', _pins('3V3_RADAR_SW', 'RADAR_RETURN'))),
                  sources=(profile.source_url, profile.datasheet_url))


def _sensor_blocks() -> tuple[TypedModuleBlock, ...]:
    sda, scl = 'I2C_SDA', 'I2C_SCL'
    return (
        _block('EnvironmentalI2C', ElectricalContract('3V3', _LOGIC, 2),
               ResourceContract(tuple(PinRequest(net, 'inout', 'right') for net in (sda, scl))),
               'Open drain I2C, SHT30 ADDR low or HDC1080 floating DAP',
               PlacementMacro(11, 9, 'preferred', 'vented perimeter away from regulator heat'),
               PhysicalModel('environment_i2c', ('3V3', sda, scl, 'GND'), (('pullup_ohm', 4700),)),
               'care_bathroom_syncope', BehaviorContract('dew point sample', 1000, 'reject stale or invalid readings'),
               (_part('temp_hum_sht30', _pins(sda, 'GND', None, scl, '3V3', None, 'GND', 'GND', None), iq_ua=2),
                _part('temp_hum_hdc1080', _pins(sda, 'GND', None, None, '3V3', scl, None), iq_ua=1)),
               (_decouple('3V3'), _r('4k7', ('3V3', sda), ('3V3', scl))),
               sources=(CATALOG['temp_hum_sht30']['datasheet'],
                        'https://atta.szlcsc.com/upload/public/pdf/source/20161217/1481939136970.pdf#page=3')),
        _block('WaterSense', ElectricalContract('3V3', _LOGIC, 1,
               connector=ConnectorContract('PROBE', '3V3', signal_nets=('WATER_ADC',))),
               ResourceContract((_adc('WATER_ADC'),)), 'Resistive probe with ADC pulldown',
               PlacementMacro(12, 11, 'required', 'probe cable exits away from RF'),
               PhysicalModel('wet_probe', ('3V3', 'WATER_ADC', 'GND'), (('pulldown_ohm', 10000),)),
               'care_bathroom_syncope', BehaviorContract('water detected', 1000, 'latch local water warning'),
               (_xh('3V3', 'WATER_ADC'),), (_r('10k', ('WATER_ADC', 'GND')),)),
        _block('DoorContact', ElectricalContract('3V3', _LOGIC, 1, 33,
               ConnectorContract('CONTACT', return_net='GND', signal_nets=('DOOR_CONTACT',))),
               ResourceContract((PinRequest('DOOR_CONTACT', 'in', 'left', rtc=True),)), 'Active-low dry contact',
               PlacementMacro(12, 11, 'required', 'accessible contact harness'),
               PhysicalModel('reed_contact', ('3V3', 'DOOR_CONTACT', 'GND'), (('pullup_ohm', 100000),)),
               'care_occupancy_governor', BehaviorContract('door transition', 100, 'no global away inference'),
               (_xh('DOOR_CONTACT', 'GND'),), (_r('100k', ('3V3', 'DOOR_CONTACT')),)),
        _radar(),
        _block('SupervisedLoop', ElectricalContract('3V3', _LOGIC, 1, 330,
               ConnectorContract('LOOP', return_net='GND', signal_nets=('EOLR_ADC',))),
               ResourceContract((_adc('EOLR_ADC'),)), 'One independent end-of-line supervised channel',
               PlacementMacro(13, 11, 'required', 'individual pair per loop'),
               PhysicalModel('supervised_loop', ('3V3', 'EOLR_ADC', 'GND'), (('top_ohm', 10000), ('bottom_ohm', 22000))),
               'care_eolr_safety', BehaviorContract('loop sample', 100, 'signal open and short separately'),
               (_xh('EOLR_ADC', 'GND'),), (_r('10k', ('3V3', 'EOLR_ADC')), _r('22k', ('EOLR_ADC', 'GND')))),
        _block('DualRangeCT', ElectricalContract('3V3', _LOGIC, 2, 1132,
               ConnectorContract('CT', return_net='VREF_DIV', signal_nets=('CT_SENSE',))),
               ResourceContract((_adc('CT_HI_ADC'), _adc('CT_LO_ADC'))), 'Isolated current transformer, buffered dual gain',
               PlacementMacro(28, 16, 'required', 'burden beside jack, quiet analog return'),
               PhysicalModel('ct_frontend', ('3V3', 'CT_SENSE', 'VREF_DIV', 'CT_HI_ADC', 'CT_LO_ADC', 'GND'),
                             (('burden_ohm', 100), ('gain_hi_range', 1), ('gain_lo_range', 1 + 22000 / 3300))),
               'care_ct_appliance', BehaviorContract('load window', 1000, 'invalidate both clipped ranges'),
               (_part('opamp_mcp6002', _pins('CT_HI', 'CT_HI', 'CT_SENSE', 'GND', 'CT_SENSE', 'CT_FB', 'CT_LO', '3V3')),),
               (_part('jack_ct_3p5mm', _pins('VREF_DIV', None, None, 'CT_SENSE', None)),
                _r('15k', ('3V3', 'VREF_DIV')), _r('10k', ('VREF_DIV', 'GND')), _r('100', ('CT_SENSE', 'VREF_DIV')),
                _r('22k', ('CT_LO', 'CT_FB')), _r('3k3', ('CT_FB', 'VREF_DIV')),
                _r('4k7', ('CT_HI', 'CT_HI_ADC'), ('CT_LO', 'CT_LO_ADC')),
                _decouple('VREF_DIV', '3V3', 'CT_HI_ADC', 'CT_LO_ADC'))),
    )


def _links() -> tuple[TypedModuleBlock, ...]:
    return (
        _block('RS485Endpoint', ElectricalContract('3V3', _LOGIC, 200, 300,
               ConnectorContract('BUS', return_net='GND', signal_nets=('RS485_A', 'RS485_B'))),
               ResourceContract((PinRequest('RS485_RX', 'in', 'right'), PinRequest('RS485_TX', 'out', 'right'),
                                 PinRequest('RS485_DE', 'out', 'right'))), 'Half duplex endpoint, DE and /RE tied',
               PlacementMacro(21, 12, 'required', '120 ohm termination at cable end only'),
               PhysicalModel('rs485_endpoint', ('3V3', 'RS485_RX', 'RS485_TX', 'RS485_DE', 'RS485_A', 'RS485_B', 'GND'),
                             (('termination_ohm', 120),)),
               'care_mesh_link', BehaviorContract('heartbeat lease', 30000, 'declare link stale'),
               (_part('rs485_sp3485', _pins('RS485_RX', 'RS485_DE', 'RS485_DE', 'RS485_TX',
                                             'GND', 'RS485_A', 'RS485_B', '3V3')),),
               (_xh('RS485_A', 'RS485_B', 'GND'), _decouple('3V3'), _r('120', ('RS485_A', 'RS485_B')),
                _r('100k', ('RS485_DE', 'GND')))),
        _block('WirelessEndpoint', ElectricalContract('3V3', _LOGIC, 0), ResourceContract(),
               'ESP-NOW uses the controller radio', PlacementMacro(18, 7.5, 'shared', 'share controller RF clearance'),
               PhysicalModel('espnow_tx_window', ('3V3', 'GND'), (('heartbeat_ms', 10000), ('shared_controller', 1))),
               'care_mesh_link', BehaviorContract('heartbeat lease', 30000, 'declare link stale'), (_part(_MCU),)),
    )


def _switched_output(name: str, gate: str, drain: str, peak: int, steady: int) -> TypedModuleBlock:
    light = name == 'NightLight'
    connector = ConnectorContract('LIGHT' if light else 'MOTOR', '3V3', drain)
    load = ExternalLoadContract(load_id=gate, name='3V3 guide light' if light else '3V3 vibration motor',
                                input_voltage_v=_LOGIC, startup_current_ma=peak, steady_current_ma=steady,
                                supply_net='3V3', return_net=drain, requires_controlled_rail=True,
                                backfeed_protection_present=True, connector=connector)
    timers = (TimerRequest(gate, 5000, True),) if light else ()
    return _block(name, ElectricalContract('3V3', (3.2, 3.5), peak, 0, connector, load),
                  ResourceContract((PinRequest(gate, 'out', 'right'),), timers),
                  'Low-side switched external load with freewheel clamp',
                  PlacementMacro(15, 12, 'required', 'clamp and switch at load connector'),
                  PhysicalModel('switched_load', ('3V3', gate, drain, 'GND'), (('startup_ma', peak), ('steady_ma', steady))),
                  'care_ups_blackout' if light else 'care_v3_node_tick',
                  BehaviorContract('blackout' if light else 'alarm', 100, 'disable output on fault'),
                  (_xh('3V3', drain),), _driver(gate, drain))


def _driver(gate: str, drain: str) -> tuple[PartCandidate, ...]:
    return (_part('nmos_ao3400a', _pins(gate, 'GND', drain)), _r('100k', (gate, 'GND')),
            _part('diode_1n4148w', _pins('3V3', drain)))


def _alert() -> TypedModuleBlock:
    active, passive = ActiveBuzzer(), PassiveTransducer()
    timer = TimerRequest('BUZZER_PWM', passive.nominal_carrier_freq_hz,
                         passive.requires_exclusive_ledc_timer, passive.catalog_id)
    return _block('AlertOutput', ElectricalContract('3V3', (3.0, 3.5), passive.rated_current_max_ma),
                  ResourceContract((PinRequest('BUZZER_PWM', 'out', 'right'),), (timer,)),
                  'Low-side buzzer, flyback clamp, active cadence or passive carrier',
                  PlacementMacro(16, 14, 'preferred', 'acoustic opening clear of enclosure ribs'),
                  PhysicalModel('alert_transducer', ('3V3', 'BUZZER_PWM', 'BUZZER_LOW', 'GND'),
                                (('active_on_ms', active.on_ms), ('active_off_ms', active.off_ms),
                                 ('passive_carrier_hz', timer.frequency_hz), ('passive_duty_permille', 500))),
                  'care_v3_node_tick', BehaviorContract('alarm', 100, 'retain alarm until acknowledged'),
                  (_part(active.catalog_id, _pins('3V3', 'BUZZER_LOW'), max_ma=ceil(active.startup_current_ma), transducer=active),
                   _part(passive.catalog_id, _pins('3V3', 'BUZZER_LOW', None, None),
                         max_ma=passive.rated_current_max_ma, transducer=passive)),
                  _driver('BUZZER_PWM', 'BUZZER_LOW'), sources=(active.datasheet_url, passive.datasheet_url))


@cache
def module_library() -> tuple[TypedModuleBlock, ...]:
    """Return the sixteen immutable module types in electrical dependency order."""
    ack = _block('HumanAck', ElectricalContract('3V3', _LOGIC, 1),
                 ResourceContract((PinRequest('ACK_BTN', 'in', 'left', rtc=True),)), 'Active-low button with RC debounce',
                 PlacementMacro(10, 10, 'preferred', 'finger access and cap travel'),
                 PhysicalModel('ack_switch', ('3V3', 'ACK_BTN', 'GND'), (('pullup_ohm', 10000), ('filter_nf', 100))),
                 'care_occupancy_governor', BehaviorContract('acknowledge', 100, 'ignore bounce and unconfirmed away gestures'),
                 (_part('sw_tactile_smd', _pins('ACK_BTN', 'ACK_BTN', 'GND', 'GND')),),
                 (_r('10k', ('3V3', 'ACK_BTN')), _decouple('ACK_BTN')))
    return (*_power_blocks(), *_sensor_blocks(), *_links(),
            _switched_output('NightLight', 'NIGHT_LIGHT_PWM', 'NIGHT_LIGHT_LOW', 150, 100), _alert(), ack)


@cache
def module_by_name(name: str, variant: str | None = None) -> TypedModuleBlock:
    """Select a type, optionally specializing AlertOutput to one auxiliary channel."""
    if name == 'AlertOutput' and variant == 'indicator':
        return _block(name, ElectricalContract('3V3', _LOGIC, 5),
                      ResourceContract((PinRequest('STATUS_LED_R', 'out', 'right'),)), 'Current limited red indicator',
                      PlacementMacro(5, 4, 'preferred', 'visible through panel'),
                      PhysicalModel('alarm_led', ('STATUS_LED_R', 'GND'), (('series_ohm', 330),)),
                      'care_v3_node_tick', BehaviorContract('alarm', 100, 'hold until acknowledged'),
                      (_part('led_red_0603', _pins('LED_ANODE', 'GND')),), (_r('330', ('STATUS_LED_R', 'LED_ANODE')),))
    if name == 'AlertOutput' and variant == 'vibration':
        return _switched_output(name, 'VIB_DRIVE', 'VIB_LOW', 100, 60)
    if variant is None:
        for block in module_library():
            if block.name == name:
                return block
    raise KeyError((name, variant))


def _supply_violations(block: TypedModuleBlock) -> list[str]:
    """Protect the source path independently of port membership and SKU identity."""
    issues = []
    if block.name == 'PowerInputUSB':
        parts = {part.lcsc_id: part.pin_maps for part in block.support_parts}
        if (parts.get('C80270') != (_pins('VBUS', 'VBUS_PROT'),)
                or parts.get('C113952') != (_pins('VBUS_PROT', 'GND'),)
                or parts.get('C23186') != (_pins('CC1', 'GND'), _pins('CC2', 'GND'))
                or parts.get('C22809') != (_pins('VBUS_PROT', 'VBUS_SENSE_ADC'),)
                or parts.get('C25804') != (_pins('VBUS_SENSE_ADC', 'GND'),)
                or dict(block.physical.parameters).get('hold_ma_at_40c') != 820):
            issues.append('usb_protection')
    elif block.name == 'PowerORing':
        parts = {part.lcsc_id: part.pin_maps for part in block.candidates + block.support_parts}
        if (parts.get('C15127') != (_pins('OR_GATE', 'VSYS', 'VBAT'),)
                or parts.get('C2480') != (_pins('VSYS', 'VBUS_PROT'),)
                or parts.get('C21190') != (_pins('VBUS_PROT', 'OR_GATE'),)
                or parts.get('C25803') != (_pins('OR_GATE', 'GND'),)):
            issues.append('source_isolation')
    elif block.name == 'LowDropoutRail':
        ratings = {'C82942': (500, 260), 'C485517': (1000, 475)}
        if any(p.pin_maps != (_pins('VIN', 'GND', 'VIN', None, '3V3'),)
               or (p.max_ma, p.v_dropout_mv) != ratings.get(p.lcsc_id) for p in block.candidates):
            issues.append('ldo_binding')
    return issues


def _harness_ok(block: TypedModuleBlock, part: PartCandidate) -> bool:
    connector = block.electrical.connector
    if not connector:
        return False
    if block.name == 'RadarPresence':
        conductors = ('3V3_RADAR_SW', 'RADAR_RETURN', None, None, 'RADAR_OUT')
    elif connector.ref == 'UART0':
        conductors = ('3V3', 'GND', 'TXD0', 'RXD0')
    else:
        conductors = tuple(net for net in (connector.supply_net, *connector.signal_nets, connector.return_net) if net)
    count = len(conductors)
    if count not in _XH or (count == 5 and block.name != 'RadarPresence'):
        return False
    key, name, pitch = _XH[count]
    return (part.catalog_id == key and part.name == name and part.pin_maps == (_pins(*conductors, None, None),)
            and block.evidence.conductor_pitch_mm == pitch and block.evidence.conductor_span_mm == (count - 1) * pitch)


def _violations(block: TypedModuleBlock) -> list[str]:
    issues = _supply_violations(block)
    resources = block.resources
    roles = {p.role for p in resources.gpio}
    if len(roles) != len(resources.gpio) or roles != set(block.firmware.roles) or not roles.issubset(block.schematic.ports):
        issues.append('gpio_binding')
    if any(p.direction != 'in' and p.adc1 for p in resources.gpio):
        issues.append('adc1_direction')
    if not block.candidates or not block.physical.pins or block.behavior.deadline_ms <= 0:
        issues.append('incomplete_contract')
    candidates = {p.catalog_id for p in block.candidates}
    for timer in resources.ledc_timer:
        if (timer.role not in roles or timer.frequency_hz <= 0 or
                (timer.candidate_id is not None and timer.candidate_id not in candidates)):
            issues.append('ledc_binding')
    parts = block.candidates + block.support_parts
    harnesses = [p for p in parts if p.catalog_id.startswith('conn_xh_')]
    if block.electrical.connector and block.electrical.connector.ref not in ('CT', 'USB'):
        if len(harnesses) != 1 or not _harness_ok(block, harnesses[0]):
            issues.append('xh_harness')
    elif harnesses:
        issues.append('xh_harness')
    for candidate in block.candidates:
        device = candidate.transducer
        if device:
            timers = [t for t in resources.ledc_timer if t.candidate_id in (None, candidate.catalog_id)]
            if device.lcsc_id != candidate.lcsc_id or len(timers) != int(device.requires_ac_carrier):
                issues.append('acoustic_binding')
            elif isinstance(device, PassiveTransducer) and not (
                    timers[0].exclusive and timers[0].frequency_hz == device.nominal_carrier_freq_hz):
                issues.append('passive_timer')
            low, high = block.electrical.voltage_v
            if not device.rated_voltage_v[0] <= low <= high <= device.rated_voltage_v[1]:
                issues.append('acoustic_domain')
            if device.requires_flyback_diode and not any(
                    p.lcsc_id == 'C81598' and _pins('3V3', 'BUZZER_LOW') in p.pin_maps for p in block.support_parts):
                issues.append('flyback_missing')
    for part in parts:
        actual = (part.lcsc_id, part.library_class, part.symbol_uuid)
        if actual != _ELIB[part.catalog_id][:3] or part.lcsc_id not in block.evidence.lcsc_ids:
            issues.append('part_evidence')
        if part.catalog_id in CATALOG:
            reference = CATALOG[part.catalog_id]
            if (reference['lcsc_id'], reference['library_class']) != actual[:2]:
                issues.append('catalog_mismatch')
        if part.quantity == 0 and block.name != 'WirelessEndpoint':
            issues.append('missing_placement')
        if any(not pins or len(dict(pins)) != len(pins) for pins in part.pin_maps):
            issues.append('pin_map')
    if block.name != 'WirelessEndpoint':
        for candidate in block.candidates:
            nets = {net for part in (candidate, *block.support_parts) for pins in part.pin_maps for _, net in pins}
            if not set(block.schematic.ports).issubset(nets):
                issues.append('unconnected_port')
    electrical = block.electrical
    load = electrical.external_load
    if load:
        connector = electrical.connector
        # Check the actual switch nodes independently of what the cable requires.
        outputs = {pin.role for pin in resources.gpio if pin.direction == 'out'}
        switches = {pins for p in block.support_parts if p.lcsc_id == 'C20917' for pins in p.pin_maps}
        controlled = any(_pins(gate, 'GND', load.return_net) in switches for gate in outputs)
        if load.requires_controlled_rail and not controlled:
            issues.append('missing_switch')
        if (not connector or connector != load.connector or connector.supply_net != load.supply_net
                or connector.return_net != load.return_net):
            issues.append('connector_load_mismatch')
        elif not power_qualification(case_id=block.name, source_rail=connector.supply_net,
                                     source_voltage_v=electrical.voltage_v, available_peak_current_ma=electrical.peak_ma,
                                     path_drop_v=(0.0, 0.04), switch_drop_v=(0.0, 0.06), load=load,
                                     return_net=load.return_net, harness_return_net=connector.return_net,
                                     supply_controlled=controlled)['ok']:
            issues.append('external_load_domain')
    if block.name == 'RadarPresence':
        if (load != ExternalLoadContract.radar_rd_03l_v2('RADAR') or electrical.supply_net != '3V3'
                or not any(p.lcsc_id == 'C15127' and _pins('RADAR_GATE_N', '3V3', '3V3_RADAR_SW') in p.pin_maps
                           for p in block.support_parts)
                or _pins('MMWAVE_PWR_GATE', 'GND', 'RADAR_GATE_N') not in switches
                or len(block.candidates) != 1 or block.candidates[0].lcsc_id != 'C146128'
                or 'xh_harness' in issues):
            issues.append('radar_harness')
    return issues


def _harness_evidence(db: Path, found: dict) -> dict:
    from tools.eda_boundary.v3_elib import _component, _connect, _pads, _pins as symbol_pins, _xh_geometry

    geometry = {}
    with closing(_connect(db)) as con:
        for count, (key, name, pitch) in _XH.items():
            sku = _ELIB[key][0]
            device = found[sku]
            pins = symbol_pins(_component(con, device['symbol_uuid'], 2)[1])
            pads = _pads(_component(con, device['footprint_uuid'], 4)[1])
            if (device['manufacturer_part'] != name or pins != {str(i): str(i) for i in range(1, count + 3)}
                    or pins.keys() != pads.keys()):
                raise ValueError(f'{sku}: wrong harness identity or terminal numbers')
            measured = _xh_geometry(pads, count)
            if not measured['pitch_250_ok' if pitch == 2.50 else 'pitch_254_ok']:
                raise ValueError(f'{sku}: expected {pitch:.2f} mm conductor spacing')
            geometry[sku] = measured
    return geometry


def module_qualification(*, db: Path | None = None) -> dict:
    """Check the offline contracts, optionally re-resolving every SKU in a local elib."""
    blocks = module_library()
    names = [b.name for b in blocks]
    entries = [(b.name, b) for b in blocks]
    entries.extend((f'AlertOutput.{v}', module_by_name('AlertOutput', v)) for v in ('indicator', 'vibration'))
    checks = {key: _violations(block) for key, block in entries}
    parts = {p.lcsc_id: p for _, block in entries for p in block.candidates + block.support_parts}
    library = {'source': 'lceda-std.elib', 'live_lookup': db is not None, 'sku_count': len(parts),
               'classes': {sku: part.library_class for sku, part in sorted(parts.items())}}
    if db is not None:
        from tools.eda_boundary.v3_elib import lookup_bom
        try:
            found = lookup_bom(parts, db=db)
            library['xh_geometry'] = _harness_evidence(db, found)
        except (sqlite3.Error, OSError, ValueError) as exc:
            library['error'] = str(exc)
        else:
            library['mismatched'] = [sku for sku, part in parts.items() if
                                     (found[sku]['jlcpcb_class'], found[sku]['symbol_uuid']) !=
                                     (part.library_class, part.symbol_uuid)]
            ratings = {'C80270': {'Hold Current': '1A', 'Trip Current': '1.95A'},
                       'C82942': {'Output Current': '500mA', 'Dropout Voltage': '260mV@(200mA)'},
                       'C485517': {'Output Current': '1A', 'Dropout Voltage': '475mV@(1A)'}}
            library['supply'] = {}
            for sku, expected in ratings.items():
                device = found[sku]
                actual = {key: device['attributes'].get(key) for key in expected}
                library['supply'][sku] = {'part': device['manufacturer_part'], 'ratings': actual,
                                          'datasheet': device['datasheet']}
                if actual != expected or device['manufacturer_part'] != parts[sku].name:
                    library['mismatched'].append(sku)
    ok = (len(set(names)) == len(names) == 16 and not any(checks.values())
          and not library.get('error') and not library.get('mismatched'))
    summaries = {key: {'ok': not checks[key], 'violations': checks[key],
                       'lcsc_ids': list(block.evidence.lcsc_ids)} for key, block in entries}
    return {'schema': 'wish2care.module-qualification/v3', 'ok': ok,
            'status': 'BLOCKED' if 'error' in library else 'PASS' if ok else 'FAIL',
            'module_count': len(names), 'names': names, 'library': library,
            'modules': {key: summaries[key] for key in names},
            'variants': {key: value for key, value in summaries.items() if key not in names}}
