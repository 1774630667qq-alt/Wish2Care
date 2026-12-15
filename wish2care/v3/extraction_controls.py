"""Measure physical invariance and adversarial controls on native PCB copies."""
from __future__ import annotations

from hashlib import sha256

from .cosim import _OFF
from .modules import module_by_name
from .physical_faults import mutated_board
from .physics_extractor import Blocked, Circuit, extract
from .power_model import power_segment
from .sense_model import _deck, _solve, sense_trace


def _power(hub, wet, *, supply=5., buzzer=False):
    powered = supply > 0
    command = dict(_OFF, buzzer=buzzer, radar_gate=powered, duty_permille=120 if powered else 0)
    return power_segment(hub, wet, 0, 1600, [command], vbus=[(0, 0.), (500, supply), (1600, supply)],
                         battery_v=3.0 if powered else 0., wet_battery_v=3.8 if powered else 0.)


def _sensors(hub, *, supply=3.3):
    return sense_trace(hub, stop_us=20000, loops=[(0, 'ARMED'), (4500, 'PANIC'), (9000, 'OPEN'), (14000, 'SHORT')],
                       watts=1800 if supply else 0., supply_v=supply)


def _digest(deck):
    return sha256(deck.encode()).hexdigest()


def input_polarity(hub: Circuit, decks=None) -> dict:
    """Isolate the USB protection branch under a 100 mA limited bench source.

    C113952's native cathode stroke and band are on pad 1. Use the port
    contract for polarity only. No avalanche or thermal prediction is made.
    """
    tvs = hub.between('TVS', 'GND', 'VBUS_PROT')
    fuse = hub.between('FUSE', 'VBUS', 'VBUS_PROT')
    lower = fuse['source']['attributes']['Resistance - Initial (Ri) (Min)']
    resistance = float(lower.removesuffix('mΩ')) / 1000 + hub.r(fuse, '1') + hub.r(fuse, '2')
    port = next(p for p in module_by_name('PowerInputUSB').support_parts if p.lcsc_id == tvs['lcsc_id'])
    expected = dict(port.pin_maps[0])
    lines = ['* D1 polarity only, USB 5 V / 50 ohm test source per arm, charger and system disconnected',
             'Vusb usb 0 5', '.model clamp D(Is=1e-10 N=1.5 Rs=0.05)']
    for label, pins in [('fitted', tvs['pin_nets']), ('contract', expected)]:
        nodes = {'GND': '0', 'VBUS_PROT': label}
        lines.extend([f'Rsrc_{label} usb in_{label} 50', f'Rf_{label} in_{label} {label} {resistance:.15g}',
                      f'D_{label} {nodes[pins["2"]]} {nodes[pins["1"]]} clamp'])
    deck = _deck(lines, '.op', ['fitted', 'contract'])
    if decks is not None:
        decks['D1-input-polarity.cir'] = deck
    (_, fitted, contract), = _solve(deck, None)
    return dict(ref=tvs['ref'], lcsc_id=tvs['lcsc_id'], pad_1_cathode=tvs['pin_nets']['1'],
                pad_2_anode=tvs['pin_nets']['2'], expected_cathode=expected['1'],
                fitted_v=fitted, contract_v=contract, source_series_ohm=50, status='BLOCKED'
                if tvs['pin_nets']['1'] != expected['1'] or fitted < 4.35 else 'PASS')


def extraction_controls(hub: Circuit, wet: Circuit, pager: Circuit, *, decks=None) -> dict:
    nominal = _power(hub, wet)
    sensors = _sensors(hub)
    names = {}
    renamed = []
    for circuit in (hub, wet, pager):
        with mutated_board(circuit.path, rename=True) as path:
            other = extract(path)
            renamed.append(other)
            changed = sorted(circuit.parts.keys() - other.parts.keys())
            names[path.name] = dict(changed=changed, original=circuit.electrical_digest(),
                                    renamed=other.electrical_digest())
    renamed_supply = _power(*renamed[:2])
    renamed_sensors = _sensors(renamed[0])
    if list(nominal.us) != list(renamed_supply.us) or list(sensors.us) != list(renamed_sensors.us):
        raise Blocked('renaming_changed_transient_grid')
    power_delta = max(abs(x-y) for net in ('vsys', 'rail', 'sense', 'battery', 'wet_rail')
                      for x, y in zip(getattr(nominal, net), getattr(renamed_supply, net), strict=True))
    sense_delta = 0.
    for t in sensors.us:
        a, b = sensors.at(t), renamed_sensors.at(t)
        sense_delta = max(sense_delta, *(abs(a[k] - b[k]) for k in ('lo', 'hi', 'eolr', 'vref')))
    zero = _power(hub, wet, supply=0.)
    silent = _sensors(hub, supply=0.)
    with mutated_board(hub.path, cut=True) as path:
        isolated = extract(path)
        cut = _power(isolated, wet)
    try:
        with mutated_board(hub.path, fault='R22=C999999999') as path:
            extract(path)
    except Blocked as exc:
        unknown = dict(status='BLOCKED', reason=exc.reason, **exc.detail)
    else:
        raise Blocked('accepted_unknown_sku')
    sounding = _power(hub, wet, buzzer=True)
    cases = {'D1-powered': nominal, 'D1-open': cut, 'D1-buzzer': sounding, 'D1-zero': zero,
             'D2-D3-loaded': sensors, 'D2-D3-zero': silent}
    if decks is not None:
        decks.update({f'{k}.cir': v.deck for k, v in cases.items()})
    instances = {c.path.name: c.instances() for c in (hub, wet, pager)}
    loops = {name: [p['ports']['EOLR_ADC'] for p in rows if p['module'] == 'SupervisedLoop']
             for name, rows in instances.items()}
    checks = dict(invariant=all(v['changed'] and v['original'] == v['renamed'] for v in names.values())
                  and max(power_delta, sense_delta) <= 1e-6,
                  domains=loops[hub.path.name] == ['EOLR1_ADC', 'EOLR2_ADC']
                  and any(p['module'] == 'DualRangeCT' for p in instances[hub.path.name])
                  and any(p['module'] == 'RadarPresence' for p in instances[wet.path.name]),
                  zero=zero.max_abs_v == silent.max_abs_v == 0.,
                  open=nominal.deck != cut.deck and nominal.sense[-1] > 1.74 and max(map(abs, cut.sense)) <= 1e-9
                  and cut.rail[-1] >= 3., unknown=unknown['reason'] == 'unknown_part_parameter'
                  and unknown.get('lcsc_id') == 'C999999999', buzzer=sounding.load_a[-1] > nominal.load_a[-1])
    return dict(ok=all(checks.values()), checks=checks, loops=loops, instances=instances, renaming=names,
                max_power_delta_v=power_delta, max_sense_delta_v=sense_delta,
                zero_max_abs_v={'D1': zero.max_abs_v, 'D2_D3': silent.max_abs_v},
                sense_v={'connected': nominal.sense[-1], 'cut': cut.sense[-1]},
                load_a={'silent': nominal.load_a[-1], 'buzzer': sounding.load_a[-1]},
                deck_sha256={k: _digest(v.deck) for k, v in cases.items()}, unknown=unknown)
