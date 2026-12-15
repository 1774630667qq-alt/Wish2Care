"""E1: compare the physical pull-cord stimulus with the compiled node's events."""
from __future__ import annotations

from itertools import product

from .cosim_bridge import Host
from .modules import module_by_name
from .physical_faults import mutated_board
from .physics_extractor import Circuit, extract
from .sense_model import corner_voltages, sense_trace


_TICK_US = 10_000
_EDGES = [(0, 'ARMED'), (30_000, 'PANIC'), (60_000, 'OPEN')]
_STATES = ('SHORT', 'PANIC', 'ARMED', 'OPEN')
_OBSERVATIONS = ('state', 'confirmed', 'stable_frames', 'active_events', 'pending_events', 'alarm',
                 'frame_kind', 'frame_events')


def _divider(hub: Circuit, net: str) -> dict:
    # Compare with the module contract only to identify the implicated leg.
    # The solver uses the extracted parts for both arms, even on a fault run.
    top = hub.between('R', '3V3', net)
    bottom = hub.between('R', net, 'GND')
    design = dict(module_by_name('SupervisedLoop').physical.parameters)
    leg, part = ('top_ohm', top) if top['value_si'] != design['top_ohm'] else ('bottom_ohm', bottom)
    return {'board': hub.path.name, 'net': net, 'ref': part['ref'], 'actual_lcsc_id': part['lcsc_id'],
            'actual_ohm': part['value_si'], 'expected_ohm': design[leg],
            'top_ohm': top['value_si'], 'bottom_ohm': bottom['value_si']}


def _headroom(host: Host, state: str, mv: float, *, worst_case: bool = False) -> tuple[float, int]:
    """Signed margin to the limiting C threshold, after the node has classified.

    For corners, entry from below must clear the preceding state's higher hold
    threshold. In the ARMED → PANIC → OPEN scenario no such boundary is held.
    """
    margins = []
    if state != 'SHORT':
        lower_state = _STATES[_STATES.index(state) - 1]
        lower = (host.hysteresis if worst_case else host.thresholds)[lower_state]
        margins.append((mv - lower, lower))
    if state != 'OPEN':
        upper = host.thresholds[state]
        margins.append((upper - mv, upper))
    return min(margins)


def evaluate_loop(hub: Circuit, host: Host, *, loop_net: str = 'EOLR1_ADC',
                  decks: dict[str, str] | None = None) -> dict:
    """Exercise one physical channel in isolated firmware loop slot zero, without ACK."""
    divider = _divider(hub, loop_net)
    trace = sense_trace(hub, stop_us=90_000, loops=_EDGES, loop_net=loop_net)
    if decks is not None:
        case = 'nominal' if divider['actual_ohm'] == divider['expected_ohm'] else 'fault'
        decks[f'E1-{case}.cir'] = trace.deck
    host.reset(eolr=True)
    samples = []
    counterexample = None
    previous = None
    pending = 0
    for edge, stimulus in _EDGES:
        # Centre the ticks between edges. The same C instance sees all nine ADC reads.
        for offset in range(_TICK_US // 2, 3 * _TICK_US, _TICK_US):
            time_us = edge + offset
            mv = trace.at(time_us)['eolr'] * 1000
            adc = round(mv)
            result = host.tick(time_us, eolr_mv=adc)
            samples.append({'time_us': time_us, 'stimulus': stimulus, 'measured_mv': mv, 'adc_mv': adc,
                            **{key: result[key] for key in _OBSERVATIONS}})

        phase = samples[-3:]
        last = phase[-1]
        expected = 'CARE_V3_' + stimulus
        prior = previous or 'ARMED'
        held = all(s['state'] == 'CARE_V3_' + prior and s['confirmed'] == (previous is not None)
                   and s['active_events'] == host.loop_events[prior] and s['pending_events'] == pending
                   and s['alarm'] == bool(pending) for s in phase[:2])
        pending |= host.loop_events[stimulus]
        # Active is the current loop condition. Pending and alarm retain an earlier
        # PANIC even if the broken cord subsequently looks like a healthy loop.
        ok = (held and [s['stable_frames'] for s in phase] == [1, 2, 3] and last['confirmed']
              and last['state'] == expected and last['active_events'] == host.loop_events[stimulus]
              and last['pending_events'] == pending and last['alarm'] == bool(pending)
              and last['frame_events'] == pending)
        if not ok and counterexample is None:
            _, threshold = _headroom(host, stimulus, last['measured_mv'])
            counterexample = {**divider, **last, 'expected': expected, 'actual': last['state'],
                              'expected_active_events': host.loop_events[stimulus],
                              'expected_pending_events': pending, 'held_until_third_frame': held,
                              'threshold_mv': threshold}
        previous = stimulus
    return {**divider, **samples[-1], 'firmware_loop_index': 0, 'samples': samples,
            'counterexample': counterexample, 'ok': counterexample is None}


def _corners(hub: Circuit, host: Host, decks: dict[str, str] | None) -> dict:
    rows = corner_voltages(hub, decks=decks)
    required = {(state, tol, 1 + up * tol, 1 + down * tol)
                for state, tol, up, down in product(_STATES, (0.01, 0.05), (-1, 1), (-1, 1))}
    observed = set()
    minima = {}
    for row in rows:
        state = row['state']
        observed.add((state, row['tolerance'], row['up_scale'], row['down_scale']))
        adc = round(row['mv'])
        host.reset(eolr=True)
        for time_us in (0, _TICK_US, 2 * _TICK_US):
            result = host.tick(time_us, eolr_mv=adc)
        margin, limiting = _headroom(host, state, row['mv'], worst_case=True)
        minima[state] = min(minima.get(state, margin), margin)
        ok = (result['confirmed'] and result['stable_frames'] == 3 and result['state'] == 'CARE_V3_' + state
              and result['active_events'] == host.loop_events[state] and margin > 0)
        row.update(adc_mv=adc, actual=result['state'], active_events=result['active_events'],
                   stable_frames=result['stable_frames'], margin_mv=margin, threshold_mv=limiting, ok=ok)
    return {'ok': observed == required and len(rows) == len(required) and all(r['ok'] for r in rows),
            'thresholds_mv': {key: host.thresholds[key] for key in _STATES[:-1]},
            'hysteresis_mv': host.hysteresis, 'min_margin_mv': minima, 'cases': rows}


def run_e1(hub: Circuit, host: Host, *, decks: dict[str, str] | None = None) -> dict:
    """The negative control passes E1 only when the gate catches the missed OPEN."""
    nominal = evaluate_loop(hub, host, decks=decks)
    with mutated_board(hub.path, fault='R22=C25804') as path:
        fault = evaluate_loop(extract(path), host, decks=decks)
    corners = _corners(hub, host, decks)
    error = fault['counterexample']
    ok = (nominal['ok'] and corners['ok'] and nominal['actual_lcsc_id'] == 'C31850'
          and nominal['actual_ohm'] == 22_000 and abs(nominal['measured_mv'] - 2268.75) < 2
          and error is not None and error['expected'] == 'CARE_V3_OPEN' and error['actual'] == 'CARE_V3_ARMED'
          and error['ref'] == 'R22' and error['actual_lcsc_id'] == 'C25804' and error['actual_ohm'] == 10_000
          and abs(error['measured_mv'] - 1650) < 2 and error['held_until_third_frame']
          and [s['stable_frames'] for s in fault['samples'][-3:]] == [1, 2, 3] and error['confirmed']
          and error['active_events'] == 0 and error['pending_events'] == host.loop_events['PANIC']
          and error['alarm'] and not error['frame_events'] & host.loop_events['OPEN'])
    return {'ok': ok, 'nominal': nominal, 'fault': fault, 'corners': corners, 'counterexample': error}
