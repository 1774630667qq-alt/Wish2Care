"""D2/D3. Solve the Hub's loaded CT reference and both supervision inputs together."""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
from itertools import product
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from ..runners.ngspice_runner import run_ngspice_batch
from ..toolchain import toolchain_root
from .physics_extractor import Blocked, Circuit


_LOOPS = {'EOLR1_ADC': '1', 'EOLR2_ADC': '2'}
_STATES = ('SHORT', 'PANIC', 'ARMED', 'OPEN')
_PERIOD_US = 20_000


@dataclass
class SenseTrace:
    us: list[float]
    deck: str
    max_abs_v: float
    _values: list[tuple[float, ...]]
    channels: tuple[str, ...] = ('eolr', 'lo', 'hi', 'vref')

    def at(self, time_us: int) -> dict[str, float]:
        """Interpolate the adaptive SPICE time grid at an absolute ADC timestamp."""
        if not 0 <= time_us <= self.us[-1]:
            raise ValueError('ADC time outside transient')
        i = bisect_left(self.us, time_us)
        point = self._values[i]
        if self.us[i] != time_us:
            fraction = (time_us - self.us[i-1]) / (self.us[i] - self.us[i-1])
            point = tuple(a + fraction * (b - a) for a, b in zip(self._values[i-1], point))
        return dict(zip(self.channels, point, strict=True))


def _solve(deck, executable):
    tmp = toolchain_root(ci=os.environ.get('CI') == 'true') / 'tmp'
    tmp.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='v3-sense-', dir=tmp.resolve()) as work:
        result = run_ngspice_batch(deck, output_dir=work, executable=executable)
        data = Path(work) / 'sense.dat'
        if not result['ok'] or not data.is_file() or 'aborted' in result['stderr'].lower():
            raise RuntimeError(f"ngspice sense: {result['stderr']} {result['stdout'][-500:]}")
        with data.open(encoding='ascii') as rows:
            for line in rows:
                row = tuple(map(float, line.split()))
                if not all(map(math.isfinite, row)):
                    raise ValueError('nonfinite ngspice sense result')
                yield row


def _deck(lines, analysis, probes, *, currents=()):
    columns = [*(f'v({n})' for n in probes), *(f'i({n})' for n in currents)]
    return '\n'.join([*lines, '.options reltol=1e-6', analysis, '.control', 'set numdgt=15',
                      'set wr_singlescale', 'run', 'wrdata sense.dat ' + ' '.join(columns),
                      'quit', '.endc', '.end', ''])


def _wire(lines, label, net, ohms):
    """Collapse coincident pads. Never replace a missing copper path by a short."""
    if ohms == 0:
        return net
    lines.append(f'R_{label} {net} {label} {ohms:.15g}')
    return label


def _mcu_pad(board, net):
    mcu = board.one('MCU', {'2': '3V3'})
    pads = [pin for pin, signal in mcu['pin_nets'].items() if signal == net]
    if len(pads) != 1:
        raise Blocked('unresolved_mcu_pad', net=net, matches=len(pads))
    board.r(mcu, pads[0])
    return pads[0]


def _ct(hub, lines, watts):
    jack = hub.one('CONNECTOR', {'1': 'VREF_DIV', '4': 'CT_SENSE'})
    amp = hub.one('OPAMP', {'1': 'CT_HI', '2': 'CT_HI', '3': 'CT_SENSE', '4': 'GND',
                            '5': 'CT_SENSE', '6': 'CT_FB', '7': 'CT_LO', '8': '3V3'})
    for net in ('CT_LO_ADC', 'CT_HI_ADC'):
        _mcu_pad(hub, net)  # High-Z ADC probes have no DC copper drop.
    for pin in ('2', '3', '4', '5', '6', '8'):
        hub.r(amp, pin)
    # 220 V rms, unity PF, 2000:1 clamp. The current source spans the two
    # actual jack contacts. The secondary voltage follows the fitted burden.
    peak = math.sqrt(2) * watts / (220 * 2000)
    lines.append('* External isolated SCT-013-000, 50 Hz, 2000:1, unity PF at 220 Vrms')
    sleeve = _wire(lines, 'sleeve', 'VREF_DIV', hub.r(jack, '1'))
    tip = _wire(lines, 'tip', 'CT_SENSE', hub.r(jack, '4'))
    lines.append(f'Ict {sleeve} {tip} SIN(0 {peak:.15g} 50)')
    resistors = {}
    for label, a, b in (('bias', '3V3', 'VREF_DIV'), ('return', 'VREF_DIV', 'GND'),
                        ('burden', 'CT_SENSE', 'VREF_DIV'), ('fb', 'CT_LO', 'CT_FB'),
                        ('gain', 'CT_FB', 'VREF_DIV'), ('hi', 'CT_HI', 'CT_HI_ADC'),
                        ('lo', 'CT_LO', 'CT_LO_ADC')):
        resistors[label] = hub.resistance(a, b)
        lines.append(f"R{label} {a} {b if b != 'GND' else '0'} {resistors[label]:.15g}")
    for net in ('VREF_DIV', 'CT_HI_ADC', 'CT_LO_ADC'):
        cap = hub.between('C', net, 'GND')
        pad = _wire(lines, 'pad_' + net, net, hub.r(cap, '1') + hub.r(cap, '2'))
        lines.append(f"C{net} {pad} 0 {cap['value_si']:.15g}")
    # Both channels sense CT_SENSE. The feedback return sinks/sources current
    # into the unbuffered divider, including when the LO output hits a rail.
    # Eliminate the ideal amplifier's algebraic loop (V+ = V- before clipping).
    # Keep the physical feedback branch in the solve to load the divider.
    low_gain = 1 + resistors['fb'] / resistors['gain']
    lines.append('* MCP6002, ideal closed loop, rail clamps, no GBW/slew model')
    for out, gain in (('1', 1.), ('7', low_gain)):
        net = hub.node(amp, out)
        source = _wire(lines, 'out_' + net, net, hub.r(amp, out))
        target = f'v(VREF_DIV)+{gain:.15g}*v(CT_SENSE,VREF_DIV)'
        lines.append(f'B{net} {source} 0 V={{max(0,min(v(3V3),{target}))}}')


def _field(state, parallel):
    # The 040 lab fixture selects the button resistor in place of the EOL.
    # The R6 manual instead leaves the EOL in parallel when pressed.
    return {'SHORT': 1 / 0.01, 'PANIC': 1 / 3300 + (1 / 10000 if parallel else 0),
            'ARMED': 1 / 10000, 'OPEN': 0.0}[state]


def _stimulus(loops, parallel, offset):
    value = _field(loops[0][1], parallel)
    if len(loops) == 1:
        return str(value)
    # Use a zero-volt current probe for the conductance command, so there is
    # no auxiliary voltage rail. The contact closes at the stated integer us.
    points = [f'0 {value}']
    for time, state in loops[1:]:
        points.append(f'{(time + offset) * 1000 - 1}n {value}')
        value = _field(state, parallel)
        points.append(f'{time + offset}u {value}')
    return 'PWL(' + '\n+ '.join(points) + ')'


def _loops(hub, lines, selected, scales, command, suffix=''):
    if selected in _LOOPS:
        ports, ground = _LOOPS, '3'
    else:
        ports, ground = {selected: '1'}, '2'
    jack = hub.one('CONNECTOR', {ground: 'GND', **{pin: net for net, pin in ports.items()}})
    common = _wire(lines, 'common' + suffix, '0', hub.r(jack, ground))
    for net, pin in ports.items():
        _mcu_pad(hub, net)
        node = net + suffix
        up, down = scales if net == selected else (1., 1.)
        for rail, scale, name in (('3V3', up, 'up'), ('GND', down, 'down')):
            part = hub.between('R', rail, net)
            value = part['value_si'] * scale + hub.r(part, '1') + hub.r(part, '2')
            lines.append(f"R{name}_{node} {node} {rail if rail != 'GND' else '0'} {value:.15g}")
        pad = _wire(lines, 'field_' + node, node, hub.r(jack, pin))
        if net == selected:
            lines.extend([f'Icmd{suffix} 0 cmd{suffix} {command}', f'Vcmd{suffix} cmd{suffix} 0 0',
                          f'Bfield{suffix} {pad} {common} I={{v({pad},{common})*i(Vcmd{suffix})}}'])
        else:
            lines.append(f'Reol{suffix} {pad} {common} 10k')


def sense_trace(hub: Circuit, *, stop_us: int, loops: list[tuple[int, str]], watts: float = 0.,
                supply_v: float = 3.3, loop_net: str = 'EOLR1_ADC', scales: tuple[float, float] = (1., 1.),
                executable=None, parallel: bool = False) -> SenseTrace:
    """Return measured ADC voltages. The unselected supervision channel stays armed."""
    if (loop_net not in _LOOPS or not loops or loops[0][0] != 0 or not isinstance(stop_us, int) or stop_us <= 0
            or any(state not in _STATES or not isinstance(t, int) or t > stop_us
                   or (i and t <= loops[i-1][0]) for i, (t, state) in enumerate(loops))):
        raise ValueError('invalid supervision channel or stimulus times/states')
    if (not all(math.isfinite(v) for v in (watts, supply_v, *scales)) or watts < 0 or supply_v < 0
            or min(scales) <= 0):
        raise ValueError('invalid CT, rail or tolerance stimulus')
    offset = _PERIOD_US if watts else 0
    lines = [f'* Hub D2/D3, t=0 at {offset} us, {loop_net}, remote 10k, 3.3k button '
             + ('in parallel' if parallel else 'changeover'), f'Vrail 3V3 0 {supply_v:.15g}']
    _ct(hub, lines, watts)
    _loops(hub, lines, loop_net, scales, _stimulus(loops, parallel, offset))
    probes = {'eolr': loop_net, 'lo': 'CT_LO_ADC', 'hi': 'CT_HI_ADC', 'vref': 'VREF_DIV'}
    return _transient(lines, probes, stop_us, offset, executable)


def _transient(lines, channels, stop_us, offset=0, executable=None):
    probes = tuple(channels.values())
    end = 1 + len(probes)
    # Include all generated copper and contact nodes in the zero-power test.
    nodes = {n for line in lines if not line.startswith('*') for n in line.split()[1:3]}
    probes += tuple(sorted(nodes.difference(probes, {'0'})))
    # With no CT stimulus the network starts at DC and the only changes are
    # the piecewise-linear contacts, whose breakpoints ngspice visits exactly.
    step = 25 if offset else 1000
    deck = _deck(lines, f'.tran {step}u {stop_us + offset}u 0 {step}u', probes)
    times, values = [], []
    peak = 0.
    previous = None
    for row in _solve(deck, executable):
        if (len(row) != len(probes) + 1 or (previous is None and row[0] != 0)
                or (previous is not None and not 0 < (row[0] - previous[0]) * 1e6 <= step + .001)):
            raise ValueError('invalid ngspice sense grid')
        peak = max(peak, max(map(abs, row[1:])))
        t = row[0] * 1e6 - offset
        if t < 0:
            previous = row
            continue
        if not times and t > 0 and previous is not None:
            fraction = (offset * 1e-6 - previous[0]) / (row[0] - previous[0])
            times.append(0.)
            values.append(tuple(previous[i] + fraction * (row[i] - previous[i]) for i in range(1, end)))
        times.append(t)
        values.append(row[1:end])
        previous = row
    if not times or times[0] != 0 or abs(times[-1] - stop_us) > 1e-6:
        raise ValueError('incomplete ngspice sense transient')
    times[-1] = stop_us
    return SenseTrace(times, deck, peak, values, tuple(channels))


def corner_voltages(hub: Circuit, *, decks: dict[str, str] | None = None, executable=None,
                    parallel: bool = False) -> list[dict]:
    """Solve all independent up/down tolerance pairs in one DC operating point."""
    lines = ['* D3 corners, isolated copies of both channels sharing an ideal 3.3 V lab rail', 'Vrail 3V3 0 3.3']
    cases, probes = [], []
    for state, tol, a, b in product(_STATES, (.01, .05), (-1, 1), (-1, 1)):
        up, down = 1 + a * tol, 1 + b * tol
        suffix = f'_{len(cases)}'
        cases.append(dict(state=state, tolerance=tol, up_scale=up, down_scale=down))
        lines.append(f'* Case{suffix} {state} up={up} down={down}')
        _loops(hub, lines, 'EOLR1_ADC', (up, down), str(_field(state, parallel)), suffix)
        probes.append('EOLR1_ADC' + suffix)
    deck = _deck(lines, '.op', probes)
    if decks is not None:
        decks['E1-corners.cir'] = deck
    row, = _solve(deck, executable)
    for case, volts in zip(cases, row[1:], strict=True):
        case['mv'] = volts * 1000
    return cases
