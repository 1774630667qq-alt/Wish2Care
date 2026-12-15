"""Route a flat EasyEDA mil export and check the actual projected SES copper.

DSN coordinates are mil. SES coordinates are integer thousandths of a mil.
The original pad shapes, including NCs, remain the geometric reference.
"""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal
import hashlib
import os
from pathlib import Path
import re
import subprocess
from time import monotonic

from networkx.utils import UnionFind
from shapely import LineString, Point, Polygon, STRtree, box
from shapely.ops import nearest_points

from tools.eda_boundary.native_records import effective_records
from wish2care.toolchain import assert_non_c_drive, toolchain_root

_LAYERS = ('TopLayer', 'BottomLayer')
_POWER = {'VBUS', 'VBUS_PROT', 'VBAT', 'VSYS', 'VIN', '3V3', '3V3_RADAR_SW', 'RADAR_RETURN'}
_CLEAR = 6.6
_SLOT_CLEAR = 12.0
_FLAGS = ('--router.optimizer.enabled=false', '--router.autorouter.max_passes=20', '-l', 'en')
_EDGE = 12
_HOLE_RADIUS = 197  # conservative whole mil for the 5 mm radius
_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|[()]|[^\s()"]+|\s+')


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _parse(text):
    """Preserve quotes and atom order when re-emitting Specctra forms."""
    stack = [[]]
    end = 0
    for match in _TOKEN.finditer(text):
        _require(match.start() == end, 'malformed quoting')
        end = match.end()
        token = match[0]
        if token == '(':
            row = []
            stack[-1].append(row)
            stack.append(row)
        elif token == ')':
            _require(len(stack) > 1 and stack[-1] and isinstance(stack[-1][0], str), 'invalid close')
            stack.pop()
        elif not token.isspace():
            stack[-1].append(token)
    _require(end == len(text) and len(stack) == 1 and len(stack[0]) == 1 and
             isinstance(stack[0][0], list), 'invalid Specctra document')
    return stack[0][0]


def _emit(row):
    return '(' + ' '.join('\n' + _emit(x) if isinstance(x, list) else str(x) for x in row) + ')'


def _rows(row, key):
    return [r for r in row if isinstance(r, list) and r[0] == key]


def _one(row, key):
    found = _rows(row, key)
    _require(len(found) == 1, f'expected one {key}')
    return found[0]


def _name(token):
    return token.strip('"')


def _width(net):
    # GND traces supplement the two ground pours.
    return 20 if net in _POWER else 10


def _pairs(values):
    _require(len(values) % 2 == 0, 'unpaired coordinates')
    return list(zip(values[::2], values[1::2]))


def _num(value):
    return format(value, 'f') if value else '0'


def _shift(stack, name, dx, dy):
    """Offset a private stack by the exact opposite of its pin displacement."""
    shifted = deepcopy(stack)
    shifted[1] = name
    for _, shape in _rows(shifted, 'shape'):
        start = 2 if shape[0] == 'rect' else 3
        if shape[0] == 'circle' and len(shape) == start:
            shape.extend(['0', '0'])
        for i in range(start, len(shape), 2):
            shape[i] = _num(Decimal(shape[i]) - dx)
            shape[i + 1] = _num(Decimal(shape[i + 1]) - dy)
    return shifted


@dataclass(frozen=True)
class _Copper:
    net: str
    layer: str
    # Disks and round-ended tracks are their exact centre geometries + radius.
    geometry: Point | Polygon | LineString
    radius: float
    kind: str
    identity: str


def _shape(shape, x=0, y=0):
    kind, layer, *args = shape
    _require(layer in _LAYERS, 'unsupported copper layer')
    values = list(map(float, args))
    if kind == 'circle':
        diameter, cx, cy = values if len(values) > 1 else [*values, 0, 0]
        _require(diameter > 0, 'empty circle')
        return Point(cx + x, cy + y), diameter / 2
    if kind == 'rect':
        left, bottom, right, top = values
        polygon = box(left + x, bottom + y, right + x, top + y)
    else:
        _require(kind == 'polygon', f'unsupported shape {kind}')
        polygon = Polygon([(px + x, py + y) for px, py in _pairs(values[1:])])
    _require(polygon.is_valid and polygon.area > 0, 'invalid copper polygon')
    return polygon, 0


def _keepouts(structure, layout):
    w, h = float(layout['width']), float(layout['height'])
    radius = max(_HOLE_RADIUS, float(layout.get('hole_keepout_radius', _HOLE_RADIUS)))
    boundary = _one(structure, 'boundary')
    if _rows(boundary, 'path'):
        outline = Polygon(_pairs(list(map(float, _one(boundary, 'path')[3:]))))
    else:
        outline = box(*map(float, _one(boundary, 'rect')[2:]))
    _require(outline.is_valid and outline.hausdorff_distance(box(0, 0, w, h)) < 0.02,
             'layout/DSN outline mismatch')
    rectangles = [(0, 0, _EDGE, h), (w - _EDGE, 0, w, h),
                  (_EDGE, 0, w - _EDGE, _EDGE), (_EDGE, h - _EDGE, w - _EDGE, h)]
    for layer in _LAYERS:
        for i, bounds in enumerate([*rectangles, *layout['keepouts']]):
            _require(len(bounds) == 4 and bounds[0] < bounds[2] and bounds[1] < bounds[3],
                     'invalid keepout rectangle')
            structure.append(['keepout', f'W2C_{layer}_{i}', ['rect', layer, *bounds]])
        for i, (x, y) in enumerate(layout['holes']):
            structure.append(['keepout', f'MH_{layer}_{i}',
                              ['circle', layer, round(2 * radius, 6), x, y]])
    guards = []
    for _, label, shape in _rows(structure, 'keepout'):
        # The portable DSN writer emits non-plated cutouts as named keepouts.
        kind = 'slot' if '_NPTH' in label else 'keepout'
        guards.append(_Copper('', shape[1], *_shape(shape), kind, label))
    return outline, guards


def _protect_slots(structure, fixed):
    # FreeRouting adds the global clearance outside a keepout. Add the
    # remaining slot clearance plus one grid step for projection, while
    # retaining the original slot edges for the independent copper audit.
    extra = _SLOT_CLEAR - _CLEAR + 0.1
    for i, slot in enumerate(fixed):
        if slot.kind != 'slot':
            continue
        if slot.radius:
            shape = ['circle', slot.layer, round(2*(slot.radius + extra), 6),
                     slot.geometry.x, slot.geometry.y]
        else:
            left, bottom, right, top = slot.geometry.bounds
            shape = ['rect', slot.layer, left-extra, bottom-extra, right+extra, top+extra]
        structure.append(['keepout', f'MechanicalSlot{i}', shape])


def _clearance(a, b):
    if 'keepout' in (a.kind, b.kind):
        return 0
    if 'slot' in (a.kind, b.kind):
        return _SLOT_CLEAR
    return _CLEAR


def _prepare(text, layout, counts):
    doc = _parse(text)
    _require(doc[0].lower() == 'pcb' and _one(doc, 'resolution')[1:] == ['mil', '1000'],
             'expected EasyEDA mil 1000 DSN')
    structure = _one(doc, 'structure')
    _require([layer[1] for layer in _rows(structure, 'layer')] == list(_LAYERS) and
             _one(doc, 'wiring') == ['wiring'], 'expected unrouted two-layer board')
    place = _one(_one(doc, 'placement'), 'component')
    library = _one(doc, 'library')
    image = _one(library, 'image')
    _require(place[1] == image[1] and _one(place, 'place')[2:] == ['0', '0', 'front', '0'],
             'expected native flat placement at the origin')
    ref = _name(_one(place, 'place')[1])
    via = _one(structure, 'via')[1]
    stacks = {stack[1]: stack for stack in _rows(library, 'padstack')}
    _require(len(stacks) == len(_rows(library, 'padstack')), 'duplicate padstack')
    _check_via(stacks[via], 1)
    network = _one(doc, 'network')
    nets = _rows(network, 'net')
    owners = {}
    names = set()
    for net in nets:
        name = _name(net[1])
        pins = _one(net, 'pins')[1:]
        _require(name and name not in names and pins, 'empty or duplicate net')
        names.add(name)
        for token in pins:
            key = _name(token)
            _require(key not in owners, f'duplicate net assignment: {key}')
            owners[key] = name
    _require(nets and len(owners) > len(nets), 'no routable nets')
    counts.update(nets=len(nets), pins=len(_rows(image, 'pin')), connected=len(owners), rebased=0)
    originals = []
    seen = set()
    for i, pin in enumerate(_rows(image, 'pin')):
        _, stack, number, sx, sy = pin
        key = f'{ref}-{_name(number)}'
        _require(key not in seen, f'duplicate pin {key}')
        seen.add(key)
        name = owners.get(key, '')
        shapes = _rows(stacks[stack], 'shape')
        _require(shapes and len({s[1][1] for s in shapes}) == len(shapes), 'ambiguous pin layers')
        # The native exporter flattens layer-12 mechanical FILLs into
        # two-sided netless lands. Plated shield terminals carry a net.
        kind = 'slot' if not name and len(shapes) == 2 else 'pad'
        for _, shape in shapes:
            originals.append(_Copper(name, shape[1], *_shape(shape, float(sx), float(sy)), kind, key))
        if name:
            x, y = Decimal(sx), Decimal(sy)
            gx, gy = x.quantize(Decimal('0.1')), y.quantize(Decimal('0.1'))
            if (x, y) != (gx, gy):
                private = f'w2cPad{i}'
                _require(private not in stacks, 'padstack name collision')
                library.append(_shift(stacks[stack], private, gx - x, gy - y))
                pin[1], pin[3], pin[4] = private, _num(gx), _num(gy)
                counts['rebased'] += 1
    _require(owners.keys() <= seen, 'netlist references missing pads')
    structure[:] = [r for r in structure if not isinstance(r, list) or r[0] not in ('rule', 'grid')]
    structure.extend([['grid', key, '0.1'] for key in ('via', 'wire', 'place')])
    structure.extend([['rule', ['width', 10]], ['rule', ['clear', _CLEAR]],
                      ['rule', ['clear', _CLEAR, ['type', 'default_smd']]],
                      ['rule', ['clear', _CLEAR, ['type', 'smd_smd']]]])
    network[:] = ['network', *nets]
    for net in nets:
        network.append(['class', net[1], net[1], ['circuit', ['use_via', via]],
                        ['rule', ['width', _width(_name(net[1]))], ['clearance', _CLEAR]]])
    outline, guards = _keepouts(structure, layout)
    for pad in originals:
        _require(outline.covers(pad.geometry) and
                 outline.boundary.distance(pad.geometry) + 1e-7 >= _EDGE + pad.radius,
                 f'pad violates board edge or lies outside DSN outline: {pad.identity}')
    originals.extend(guards)
    _protect_slots(structure, originals)
    counts['keepouts'] = len(_rows(structure, 'keepout'))
    return doc, names, via, originals, outline


def _check_via(stack, scale):
    shapes = _rows(stack, 'shape')
    _require(len(shapes) == 2 and {s[1][1] for s in shapes} == set(_LAYERS), 'invalid through via')
    for _, shape in shapes:
        center, radius = _shape(shape)
        _require(radius == scale * 12 and center.equals(Point(0, 0)), 'expected 24 mil via')


def _session(doc, board, names, via):
    _require(doc[0] == 'session' and _name(doc[1]) == board and
             _name(_one(doc, 'base_design')[1]) == board, 'wrong session board')
    routes = _one(doc, 'routes')
    _require(_one(routes, 'resolution')[1:] == ['mil', '1000'], 'wrong session scale')
    stack = _one(_one(routes, 'library_out'), 'padstack')
    _require(_name(stack[1]) == via, 'changed session via')
    _check_via(stack, 1000)
    network = _one(routes, 'network_out')
    nets = _rows(network, 'net')
    _require(len(nets) == len(network)-1 and all(_name(net[1]) in names for net in nets),
             'unexpected net in router output')
    return nets


def _copper(nets, names, via, counts):
    """Check every SES primitive and yield single-segment geometry in mil."""
    counts.update(wires=0, lines=0, vias=0)
    for net in nets:
        name = _name(net[1])
        _require(name in names, f'unknown session net: {name}')
        for row in net[2:]:
            if row[0] == 'via':
                _, stack, x, y = row
                _require(_name(stack) == via, 'unexpected via stack')
                x, y = float(x), float(y)
                counts['vias'] += 1
                for layer in _LAYERS:
                    yield _Copper(name, layer, Point(x/1000, y/1000), 12,
                                  'via', f'via:{counts["vias"]}')
            else:
                _require(row[0] == 'wire' and len(row) == 2, 'unsupported SES primitive')
                _, layer, width, *coords = _one(row, 'path')
                _require(layer in _LAYERS and int(width) == 1000 * _width(name),
                         f'incorrect trace width/layer: {name}')
                points = _pairs([float(v)/1000 for v in coords])
                _require(len(points) >= 2, 'empty wire')
                counts['wires'] += 1
                for p, q in zip(points, points[1:]):
                    counts['lines'] += 1
                    yield _Copper(name, layer, LineString([p, q]), int(width)/2000,
                                  'wire', f'line:{counts["lines"]}')


def _nearby(items, margin):
    geoms = [item.geometry for item in items]
    radii = [item.radius for item in items]
    # The larger radius always finds the smaller one. A mounting hole should
    # not enlarge the search window of every trace on the board.
    query = STRtree(geoms).query(geoms, predicate='dwithin', distance=[
        2*r + margin for r in radii])
    for i, j in zip(*query):
        if radii[i] < radii[j] or (radii[i] == radii[j] and i >= j):
            continue
        a, b = (items[i], items[j]) if i < j else (items[j], items[i])
        if a.layer != b.layer or (a.kind == 'keepout' and b.kind == 'keepout'):
            continue
        gap = a.geometry.distance(b.geometry) - a.radius - b.radius
        if gap <= margin:
            yield a, b, gap


def _grid_solution(fixed, tracks):
    """Minimise total vertex displacement, locking trace slopes and clearances.

    A shared point has a single integer (x,y) even across paths and vias.
    Nearby foreign copper defines separating half-planes along minimum-distance
    normals. Constrain both ends of a segment so rounding cannot cut a corner.
    """
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp
    from scipy.sparse import coo_matrix

    points = dict.fromkeys(p for t in tracks for p in t.geometry.coords)
    _require(points, 'empty router output')
    index = {p: 2*i for i, p in enumerate(points)}
    target = np.array(list(points)).ravel() * 10
    n = len(target)
    rows, cols, vals, lower, upper = [], [], [], [], []

    def add(coeffs, lo, hi=np.inf):
        for col, value in coeffs:
            if value:
                rows.append(len(lower))
                cols.append(col)
                vals.append(value)
        lower.append(lo)
        upper.append(hi)

    # Last n variables bound each coordinate's absolute error in tenths.
    for i, v in enumerate(target):
        add([(i, 1), (n+i, 1)], v)
        add([(i, -1), (n+i, 1)], -v)
    for track in tracks:
        if track.kind != 'wire':
            continue
        p, q = track.geometry.coords
        dx, dy = ((b-a)*1000 for a, b in zip(p, q))
        _require(dx == 0 or dy == 0 or abs(abs(dx) - abs(dy)) < 1e-6, 'unsupported wire angle')
        i, j = index[p], index[q]
        x, y = int(np.sign(dx)), int(np.sign(dy))
        add([(i, y), (j, -y), (i+1, -x), (j+1, x)], 0, 0)
        if max(abs(dx), abs(dy)) < 100:
            # A sub-grid stub may disappear, but must never reverse direction.
            add([(j, x), (i, -x), (j+1, y), (i+1, -y)], 0)

    def support(item, nearest, normal):
        if item.kind in ('pad', 'keepout', 'slot'):
            return [([], 10 * np.dot(nearest, normal))]
        return [([(index[p], normal[0]), (index[p]+1, normal[1])], 0)
                for p in item.geometry.coords]

    # The automatic neckdown at a fine-pitch pin can require moving its
    # escape outward by several mil after restoring the requested width.
    movement = 3.0
    for a, b, gap in _nearby(fixed + tracks, _SLOT_CLEAR + 3 * movement):
        if (a.net and a.net == b.net) or b.kind in ('pad', 'keepout', 'slot'):
            continue
        clearance = _clearance(a, b)
        if gap >= clearance + 3 * movement:
            continue
        p, q = (pt.coords[0] for pt in nearest_points(a.geometry, b.geometry))
        distance = gap + a.radius + b.radius
        _require(distance > 0, 'router shorted foreign net')
        normal = (np.array(p) - q) / distance
        for lhs, c1 in support(a, p, normal):
            for rhs, c2 in support(b, q, -normal):
                add(lhs + rhs, 10 * (a.radius + b.radius + clearance) - c1 - c2 - 1e-7)
    matrix = coo_matrix((vals, (rows, cols)), shape=(len(lower), 2*n)).tocsc()
    slack = movement * 10
    result = milp(np.r_[np.zeros(n), np.ones(n)], integrality=np.r_[np.ones(n), np.zeros(n)],
                  bounds=Bounds(np.r_[target - slack, np.zeros(n)], np.r_[target + slack, np.full(n, slack)]),
                  constraints=LinearConstraint(matrix, lower, upper), options={'time_limit': 4})
    _require(result.x is not None, 'no clearance-preserving grid projection')
    return {p: (round(result.x[i])*100, round(result.x[i+1])*100) for p, i in index.items()}


def _project(nets, solution):
    def point(x, y):
        return solution[float(x)/1000, float(y)/1000]

    for net in nets:
        retained = []
        for row in net[2:]:
            if row[0] == 'via':
                row[2:] = point(*row[2:])
            else:
                path = _one(row, 'path')
                projected = []
                for pair in _pairs(path[3:]):
                    p = point(*pair)
                    if projected and p == projected[-1]:
                        continue
                    if len(projected) >= 2:
                        a, b = projected[-2:]
                        if (b[0]-a[0]) * (p[1]-b[1]) == (b[1]-a[1]) * (p[0]-b[0]):
                            projected.pop()
                    projected.append(p)
                if len(projected) < 2:
                    continue
                path[3:] = [v for p in projected for v in p]
            retained.append(row)
        net[2:] = retained


def _legal_segment(a, b):
    dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
    return a != b and (dx == 0 or dy == 0 or dx == dy)


def _audit(fixed, tracks, outline):
    """Compare projected copper to unmoved DSN pads, independently of CLI status."""
    components = UnionFind()
    by_net = defaultdict(set)
    errors = []
    off_grid = 0
    for item in [*fixed, *tracks]:
        if item.net:
            by_net[item.net].add(item.identity)
        if item.kind in ('wire', 'via'):
            points = [(Decimal(str(x))*10, Decimal(str(y))*10) for x, y in item.geometry.coords]
            off_grid += sum(v != int(v) for xy in points for v in xy)
            if item.kind == 'wire' and not _legal_segment(*points):
                errors.append(f'angle:{item.identity}')
            if not outline.covers(item.geometry) or outline.boundary.distance(item.geometry) < _EDGE + item.radius - 1e-7:
                errors.append(f'perimeter:{item.identity}')
    for a, b, gap in _nearby(fixed + tracks, _SLOT_CLEAR):
        if a.net and a.net == b.net:
            if gap <= 1e-7:
                components.union(a.identity, b.identity)
        else:
            limit = _clearance(a, b)
            if (gap < limit - 1e-7 or
                    (limit == 0 and gap == 0 and a.geometry.relate_pattern(b.geometry, 'T********'))):
                errors.append(f'{a.net}/{a.identity}:{b.net}/{b.identity}:{gap:.4f}')
    opens = {name: len({components[item] for item in ids}) - 1 for name, ids in by_net.items()}
    return {'unrouted': sum(opens.values()), 'violations': len(errors), 'off_grid': off_grid,
            'open_nets': {net: count for net, count in opens.items() if count},
            'findings': errors[:8], 'clearance_mil': _CLEAR, 'slot_clearance_mil': _SLOT_CLEAR,
            'grid_mil': 0.1}


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _restore_widths(nets):
    """Reject over-width output, expand any FreeRouting neckdowns before solving."""
    widened = 0
    for net in nets:
        target = 1000 * _width(_name(net[1]))
        for wire in _rows(net, 'wire'):
            path = _one(wire, 'path')
            _require(0 < int(path[2]) <= target, 'invalid router width')
            if int(path[2]) < target:
                path[2] = target
                widened += 1
    return widened


def _valid(summary, counts):
    return counts['lines'] > 0 and not any(summary[key] for key in ('unrouted', 'violations', 'off_grid'))


def audit_session(dsn: str, ses: str, layout: dict) -> dict:
    """Portable recheck of unmodified DSN input against archived projected SES."""
    counts = {}
    doc, names, via, fixed, outline = _prepare(dsn, layout, counts)
    nets = _session(_parse(ses), _name(doc[1]), names, via)
    tracks = list(_copper(nets, names, via, counts))
    summary = _audit(fixed, tracks, outline)
    return {'ok': _valid(summary, counts), 'summary': summary, 'counts': counts,
            'compensated': hashlib.sha256(_emit(doc).encode('utf-8')).hexdigest()}


def route(dsn: Path, destination: Path, layout: dict) -> dict:
    """Run the installed CLI into a fresh directory. Release only verified SES."""
    started = monotonic()
    hashes, counts, evidence = {}, {}, {}
    result = {'ok': False, 'ses': '', 'summary': {}, 'sha256s': hashes, 'counts': counts,
              'evidence': evidence}
    try:
        _require(layout['ok'] and layout['channels']['ok'] and layout['channels'].get('max_utilization', 0) <= 0.75,
                 'channel or layout gate rejected')
        destination = assert_non_c_drive(destination)
        destination.mkdir(parents=True, exist_ok=True)
        data = dsn.read_bytes()
        hashes['dsn'] = hashlib.sha256(data).hexdigest()
        doc, names, via, fixed, outline = _prepare(data.decode('utf-8-sig'), layout, counts)
        board = _name(doc[1])
        _require(re.fullmatch(r'[\w .-]+', board) and board not in ('.', '..'), 'invalid board name')
        source = destination / f'{board}.dsn'
        raw = destination / 'router.ses'
        log = destination / 'router.log'
        session = destination / 'projected.ses'
        _require(not any(p.exists() for p in (source, raw, log, session)), 'routing output already exists')
        source.write_bytes(_emit(doc).encode('utf-8'))
        hashes['compensated'] = _digest(source)
        root = toolchain_root().resolve()
        cli = root / 'freerouting' / 'freerouting-cli.exe'
        tmp = root / 'tmp'
        _require(cli.is_file(), 'FreeRouting CLI not installed in configured toolchain')
        tmp.mkdir(exist_ok=True)
        evidence.update(flags=list(_FLAGS), router_exit=None)
        with log.open('xb') as output:
            process = subprocess.run([str(cli), '-de', source.name, '-do', raw.name, *_FLAGS],
                                     env={**os.environ, **dict.fromkeys(('TEMP', 'TMP', 'TMPDIR'), str(tmp))},
                                     cwd=destination, stdout=output, stderr=subprocess.STDOUT, timeout=80)
        evidence['router_exit'] = process.returncode
        hashes['log'] = _digest(log)
        _require(process.returncode == 0 and raw.is_file(), 'FreeRouting did not produce a session')
        hashes['raw'] = _digest(raw)
        ses = _parse(raw.read_text('utf-8-sig'))
        nets = _session(ses, board, names, via)
        evidence['restored_widths'] = _restore_widths(nets)
        tracks = list(_copper(nets, names, via, counts))
        evidence['raw_lines'] = counts['lines']
        solution = _grid_solution(fixed, tracks)
        _project(nets, solution)
        tracks = list(_copper(nets, names, via, counts))
        summary = result['summary'] = _audit(fixed, tracks, outline)
        _require(_valid(summary, counts), 'projected session failed copper checks')
        session.write_bytes(_emit(ses).encode('utf-8'))
        hashes['ses'] = _digest(session)
        result.update(ok=True, ses=str(session))
    except (ValueError, KeyError, IndexError, OSError, subprocess.TimeoutExpired) as exc:
        result['error'] = str(exc)
    evidence['elapsed_s'] = round(monotonic() - started, 3)
    return result


def audit_grid(pcb: Path) -> dict:
    """Offline grid and angle gate on the live copper of one .epcb2 document."""
    lines = vias = off_grid = invalid = 0
    for header, body in effective_records(pcb, 'PCB'):
        kind = header['type']
        if kind == 'LINE' and body['layerId'] in (1, 2):
            lines += 1
            fields = ('startX', 'startY', 'endX', 'endY')
        elif kind == 'VIA':
            vias += 1
            fields = ('centerX', 'centerY')
        else:
            continue
        coords = [Decimal(str(body[key])) * 10 for key in fields]
        off_grid += sum(v != int(v) for v in coords)
        if kind == 'LINE':
            invalid += int(not _legal_segment(coords[:2], coords[2:]))
    return {'ok': lines > 0 and off_grid == invalid == 0, 'lines': lines, 'vias': vias,
            'off_grid': off_grid, 'invalid_segments': invalid, 'grid_mil': 0.1}
