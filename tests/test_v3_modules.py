from dataclasses import FrozenInstanceError, replace
import json

import pytest

from wish2care.v3.contracts import ActiveBuzzer, PassiveTransducer
from wish2care.v3.modules import module_by_name, module_library, module_qualification, _violations


def test_immutable_library_has_exact_module_domains():
    expected = {
        'PowerInputUSB', 'BatterySupply', 'PowerORing', 'LowDropoutRail', 'ESP32Controller',
        'EnvironmentalI2C', 'WaterSense', 'DoorContact', 'RadarPresence', 'SupervisedLoop',
        'DualRangeCT', 'RS485Endpoint', 'WirelessEndpoint', 'NightLight', 'AlertOutput', 'HumanAck',
    }
    library = module_library()
    assert len(library) == len(expected) and {b.name for b in library} == expected
    assert len(set(library)) == len(library)
    with pytest.raises(FrozenInstanceError):
        module_by_name('DoorContact').resources.gpio[0].rtc = False
    with pytest.raises(KeyError):
        module_by_name('WirelessEndpoint', 'vibration')
    result = module_qualification()
    assert result['ok'], result['modules']
    assert json.loads(json.dumps(result))['library']['live_lookup'] is False


def test_explicit_library_requirement_cannot_silently_use_the_snapshot(tmp_path):
    missing = tmp_path / 'missing.elib'
    result = module_qualification(db=missing)
    assert not result['ok'] and result['status'] == 'BLOCKED'
    assert not missing.exists()


def test_power_path_does_not_forward_bias_tvs_or_backfeed_cell():
    usb = module_by_name('PowerInputUSB')
    tvs = next(p for p in usb.support_parts if p.lcsc_id == 'C113952')
    assert dict(tvs.pin_maps[0]) == {'1': 'VBUS_PROT', '2': 'GND'}
    switch, = module_by_name('PowerORing').candidates
    assert dict(switch.pin_maps[0]) == {'1': 'OR_GATE', '2': 'VSYS', '3': 'VBAT'}


@pytest.mark.parametrize(('module', 'sku', 'violation'), [
    ('PowerInputUSB', 'C113952', 'usb_protection'),
    ('PowerORing', 'C15127', 'source_isolation'),
    ('PowerORing', 'C2480', 'source_isolation'),
    ('LowDropoutRail', 'C485517', 'ldo_binding'),
])
def test_supply_rejects_pin_swaps_even_when_all_nets_are_present(module, sku, violation):
    block = module_by_name(module)
    group = 'candidates' if any(p.lcsc_id == sku for p in block.candidates) else 'support_parts'
    parts = list(getattr(block, group))
    index = next(i for i, p in enumerate(parts) if p.lcsc_id == sku)
    part = parts[index]
    pins = list(part.pin_maps[0])
    (a, first), (b, second) = pins[-2:]
    pins[-2:] = [(a, second), (b, first)]
    parts[index] = replace(part, pin_maps=(tuple(pins),))
    assert violation in _violations(replace(block, **{group: tuple(parts)}))


@pytest.mark.parametrize(('module', 'sku', 'conductors'), [
    ('BatterySupply', 'C64520', ('VBAT', 'GND')),
    ('SupervisedLoop', 'C64520', ('EOLR_ADC', 'GND')),
    ('RS485Endpoint', 'C161860', ('RS485_A', 'RS485_B', 'GND')),
    ('ESP32Controller', 'C161861', ('3V3', 'GND', 'TXD0', 'RXD0')),
])
def test_harness_order_pitch_and_isolated_mounts(module, sku, conductors):
    block = module_by_name(module)
    connector, = (p for p in block.candidates + block.support_parts if p.lcsc_id == sku)
    assert dict(connector.pin_maps[0]) == {str(i): net for i, net in enumerate((*conductors, None, None), 1)}
    assert block.evidence.conductor_pitch_mm == 2.50
    assert block.evidence.conductor_span_mm == 2.50 * (len(conductors) - 1)
    wrong = replace(block.evidence, conductor_pitch_mm=2.54)
    assert 'xh_harness' in _violations(replace(block, evidence=wrong))


def test_controller_exposed_ground_and_reserved_console_have_no_floating_pads():
    controller = module_by_name('ESP32Controller')
    pins = dict(controller.candidates[0].pin_maps[0])
    assert pins.keys() == {str(i) for i in range(1, 40)}
    assert {k: v for k, v in pins.items() if v} == {
        '1': 'GND', '2': '3V3', '3': 'EN', '15': 'GND', '34': 'RXD0', '35': 'TXD0', '38': 'GND', '39': 'GND'}


def test_i2c_candidates_have_distinct_addresses_and_noninterchangeable_pinouts():
    block = module_by_name('EnvironmentalI2C')
    parts = {p.lcsc_id: p for p in block.candidates}
    assert set(parts) == {'C77361', 'C82227'}
    sht, hdc = parts['C77361'], parts['C82227']
    assert (sht.i2c_addr, hdc.i2c_addr) == ('0x44', '0x40')
    sht_pins, hdc_pins = dict(sht.pin_maps[0]), dict(hdc.pin_maps[0])
    assert sht_pins['2'] == 'GND' and sht_pins['4'] == 'I2C_SCL'
    assert hdc_pins['6'] == 'I2C_SCL' and hdc_pins['7'] is None
    assert all(pin.direction == 'inout' for pin in block.resources.gpio)
    assert all(p.library_class == 'Extended Part' for p in parts.values())


def test_radar_harness_has_no_permanent_return_and_only_ot2_connected():
    radar = module_by_name('RadarPresence')
    electrical = radar.electrical
    load = electrical.external_load
    assert load.name == 'Ai-Thinker Rd-03L_V2' and load.connector == electrical.connector
    assert load.requires_controlled_rail and load.backfeed_protection_present
    assert load.input_voltage_v == (3.0, 3.6) and electrical.peak_ma >= load.startup_current_ma >= 200
    assert electrical.supply_net == '3V3' and load.supply_net == '3V3_RADAR_SW'
    assert radar.candidates[0].lcsc_id == 'C146128'
    assert radar.evidence.conductor_pitch_mm == 2.54 and radar.evidence.conductor_span_mm == 10.16
    pin_map = dict(radar.candidates[0].pin_maps[0])
    assert pin_map == {'1': '3V3_RADAR_SW', '2': 'RADAR_RETURN', '3': None, '4': None,
                       '5': 'RADAR_OUT', '6': None, '7': None}
    assert 'MMWAVE_OUT' in radar.resources.rtc
    bypass = replace(electrical.connector, return_net='GND')
    assert 'connector_load_mismatch' in _violations(replace(radar, electrical=replace(electrical, connector=bypass)))
    assert 'radar_harness' in _violations(replace(radar, electrical=replace(electrical, supply_net='VBAT')))
    no_gate = tuple(p for p in radar.support_parts if p.lcsc_id != 'C20917')
    assert 'missing_switch' in _violations(replace(radar, support_parts=no_gate))
    marginal = replace(electrical, voltage_v=(3.05, 3.5))
    assert 'external_load_domain' in _violations(replace(radar, electrical=marginal))


def test_acoustic_drive_and_timer_are_candidate_specific():
    block = module_by_name('AlertOutput')
    active, passive = block.candidates
    assert isinstance(active.transducer, ActiveBuzzer) and isinstance(passive.transducer, PassiveTransducer)
    assert active.lcsc_id == 'C255327' and passive.lcsc_id == 'C255316'
    assert not active.transducer.requires_ac_carrier and passive.transducer.requires_ac_carrier
    timer, = block.resources.ledc_timer
    assert timer.exclusive and timer.candidate_id == passive.catalog_id
    assert timer.frequency_hz == passive.transducer.nominal_carrier_freq_hz
    assert timer.frequency_hz != module_by_name('NightLight').resources.ledc_timer[0].frequency_hz
    unclamped = tuple(p for p in block.support_parts if p.lcsc_id != 'C81598')
    assert 'flyback_missing' in _violations(replace(block, support_parts=unclamped))
    unsafe = replace(block.resources, ledc_timer=(replace(timer, exclusive=False),))
    assert 'passive_timer' in _violations(replace(block, resources=unsafe))
    unsafe = replace(block.resources, ledc_timer=(replace(timer, candidate_id=None),))
    assert 'acoustic_binding' in _violations(replace(block, resources=unsafe))


def test_optional_outputs_add_only_their_own_pin_and_load():
    led = module_by_name('AlertOutput', 'indicator')
    vibration = module_by_name('AlertOutput', 'vibration')
    assert led.firmware.roles == ('STATUS_LED_R',) and vibration.firmware.roles == ('VIB_DRIVE',)
    assert not led.resources.ledc_timer and not vibration.resources.ledc_timer
    assert vibration.electrical.external_load.connector.return_net == 'VIB_LOW'
    assert led.electrical.external_load is None


def test_resources_preserve_physical_channels_and_shared_radio_cost():
    controller = module_by_name('ESP32Controller')
    wireless = module_by_name('WirelessEndpoint')
    assert wireless.candidates[0].lcsc_id == controller.candidates[0].lcsc_id
    assert sum(p.quantity for p in wireless.candidates + wireless.support_parts) == 0
    assert not wireless.resources.gpio
    assert module_by_name('HumanAck').resources.rtc == ('ACK_BTN',)
    assert module_by_name('DualRangeCT').resources.adc1 == ('CT_HI_ADC', 'CT_LO_ADC')
    assert module_by_name('SupervisedLoop').resources.adc1 == ('EOLR_ADC',)
    assert {p.lcsc_id for p in module_by_name('RS485Endpoint').support_parts} >= {'C22787', 'C161860'}
    ldos = {p.lcsc_id: (p.max_ma, p.v_dropout_mv) for p in module_by_name('LowDropoutRail').candidates}
    assert ldos == {'C82942': (500, 260), 'C485517': (1000, 475)}
