"""M3 floorplanning in mil, Cartesian y up. Only the final origins use the 0.1 mil grid.

footprints.json is the portable projection of lceda-std.elib docType 4 by
Supplier Part. sha256 covers the original UTF-8 dataStr. Preserve all PADs
(including repeated USB shell lands), layer 12 circular cutouts and the union
bounds of copper, top silk and assembly outline (layers 3 and 48, stroke
included). The RF connector is on the module, not a motherboard copper pad.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations
import json
from math import ceil, floor
from pathlib import Path


_FOOTPRINTS = json.loads(Path(__file__).with_name('footprints.json').read_text(encoding='utf-8'))
_POWER = {'VBUS', 'VBUS_PROT', 'VBAT', 'VSYS', '3V3', '3V3_RADAR_SW', 'RADAR_RETURN'}
_EDGE = 12
_HOLE = 197  # round 5 mm radius up, never down
_MARGIN = 6.6
# Face in unrotated library coordinates. XH-2PWB and XH-5P have tails
# on -Y, opposite the JST S3B/S4B side-entry parts. For the top-entry 5P
# keep its harness side clear and face signal tails inwards.
_FACE = {'C167321': -1, 'C161860': -1, 'C161861': -1,
         'C64520': 1, 'C146128': 1, 'C128989': 1}


def footprint(sku: str) -> dict:
    """Shared read-only data. PAD rows are [number,x,y,angle,hole,shape,layer]."""
    return _FOOTPRINTS[sku]


def _rotate(x, y, angle):
    return ((x, y), (-y, x), (-x, -y), (y, -x))[angle // 90]


def _box(bounds, origin):
    x, y, angle = origin
    a, b = _rotate(*bounds[:2], angle)
    c, d = _rotate(*bounds[2:], angle)
    return [x + min(a, c), y + min(b, d), x + max(a, c), y + max(b, d)]


def _separation(a, b):
    return max(a[0] - b[2], b[0] - a[2], a[1] - b[3], b[1] - a[3])


def _template(name, group):
    """Place by electrical role, independent of ref allocation and loop ordinal."""
    rows = {}
    skus = {part['sku'] for part in group}

    def put(sku, x, y, angle=0, *, net=None, pin='1'):
        matches = [p['ref'] for p in group if p['sku'] == sku and
                   (net is None or p['pins'][pin] == net or p['pins'][pin].rsplit('_', 1)[0] == net
                    and p['pins'][pin].rsplit('_', 1)[-1].isdigit())]
        if len(matches) != 1 or matches[0] in rows:
            raise ValueError(f'{name}: expected a unique {sku} {net or ""} land pattern')
        rows[matches[0]] = (x, y, angle)

    if name == 'PowerInputUSB':
        put('C167321', 0, 0)
        put('C23186', -50, 230, 90, net='CC1')
        put('C23186', 70, 230, 90, net='CC2')
        put('C80270', 230, 220)
        put('C113952', 355, 60)
        put('C22809', 270, 330)
        put('C25804', 415, 330)
    elif name == 'BatterySupply':
        put('C64520', 0, 0)
        put('C25803', -75, -280, net='VBAT')
        put('C25803', 75, -280, net='BAT_ADC')
    elif name == 'PowerORing':
        put('C15127', 0, 0)
        put('C2480', 65, 165)
        put('C21190', 175, -35, 180)
        put('C25803', 0, -140)
        put('C45783', -185, 90, 180)
    elif name == 'LowDropoutRail':
        # TLV's input/output row runs vertically. Align both LDOs to
        # the ME6211 geometry so each rail exits directly into its MLCC.
        if 'C82942' in skus:
            put('C82942', 0, 0)
        else:
            put('C485517', 0, 0, 90)
        vin = next(p['pins']['1'] for p in group if p['sku'] != 'C45783')
        put('C45783', 190, -35, net=vin)
        put('C45783', -190, -35, 180, net='3V3')
    elif name == 'ESP32Controller':
        # Pin 2 at (+306,+354) and EN at (+256,+354). Preserve the U.FL
        # exit to the right. The edge-mounted UART gets its own slot.
        put('C328062', 0, 0)
        put('C14663', 330, 510, 90, net='3V3')
        put('C45783', 440, 535, 90)
        put('C25804', 230, 510, 270)
        put('C14663', 125, 510, 90, net='EN')
    elif name == 'UART0':
        put('C161861', 0, 0)
    elif name == 'EnvironmentalI2C':
        if 'C77361' in skus:
            put('C77361', 0, 0)
            put('C14663', 155, 50)
        else:
            put('C82227', 0, 0)
            put('C14663', 180, 0)
        put('C23162', -80, -150, 180, net='I2C_SDA', pin='2')
        put('C23162', 80, -150, net='I2C_SCL', pin='2')
    elif name == 'RadarPresence':
        put('C146128', 0, 0)
        put('C45783', -160, -270)
        put('C15127', -235, -420)
        put('C20917', -40, -430, net='RADAR_GATE_N', pin='3')
        put('C20917', 20, -285, net='RADAR_RETURN', pin='3')
        put('C25803', -210, -550, net='3V3')
        put('C25803', 0, -550, net='MMWAVE_PWR_GATE')
        put('C21190', 205, -300, 270)
    elif name in ('SupervisedLoop', 'WaterSense', 'DoorContact'):
        put('C64520', 0, 0)
        if name == 'SupervisedLoop':
            put('C25804', -90, -280)
            put('C31850', 60, -280)
        elif name == 'WaterSense':
            put('C25804', 65, -280)
        else:
            put('C25803', -90, -280)
    elif name == 'DualRangeCT':
        # PJ pins 1/4 occupy the left bank. Bridge them with the burden,
        # buffer to its left and fan out both post-filter ADCs to the west.
        put('C128989', 0, 0)
        put('C22775', -260, 30, 90)
        put('C14663', -260, -140, 270, net='VREF_DIV')
        put('C22809', -405, 190)
        put('C25804', -270, 190)
        put('C7377', -550, -55)
        put('C31850', -550, 170)
        put('C22978', -385, 30, 90)
        put('C14663', -765, 60, 180, net='3V3')
        for net, y in [('CT_HI', -160), ('CT_LO', 180)]:
            put('C23162', -765, y, 180, net=net)
            put('C14663', -920, y, 180, net=net + '_ADC')
    elif name == 'RS485Endpoint':
        put('C161860', 0, 0)
        put('C22787', -50, 295)
        put('C8963', -50, 510, 180)
        put('C14663', 185, 410)
        put('C25803', 175, 605)
    elif name == 'HumanAck':
        put('C318884', 0, 0)
        put('C25804', -90, 185)
        put('C14663', 90, 185)
    elif name == 'AlertOutput' and 'C2286' in skus:
        put('C2286', 0, 0)
        put('C23138', 175, 0, 180)
    elif name in ('NightLight', 'AlertOutput'):
        if 'C64520' in skus:
            put('C64520', 0, 0)
            put('C81598', -35, -285)
            put('C20917', 110, -425)
            put('C25803', -65, -440)
        else:
            passive = 'C255316' in skus
            put('C255316' if passive else 'C255327', 0, 0)
            side = -1 if passive else 1
            put('C81598', 280 * side, 0, 90 * side % 360)
            put('C20917', 305 * side, 200 * side, 0 if side > 0 else 180)
            put('C25803', 305 * side, -175 * side)
    else:
        raise ValueError(f'unknown placement macro {name}')
    if rows.keys() != {p['ref'] for p in group}:
        raise ValueError(f'{name}: unmatched macro members')
    return rows


@dataclass
class _Macro:
    name: str
    rows: dict
    box: list
    face: int
    ports: dict

    @property
    def width(self):
        return self.box[2] - self.box[0]

    @property
    def height(self):
        return self.box[3] - self.box[1]


def _macros(parts):
    groups = defaultdict(list)
    for ref, part in sorted(parts.items()):
        uart = part['sku'] == 'C161861' and part['module'] == 'ESP32Controller'
        groups[part['instance_id'] + ('.uart' if uart else '')].append(part)
    blocks = {}
    nets = defaultdict(set)
    for key, group in groups.items():
        name = 'UART0' if key.endswith('.uart') else group[0]['module']
        rows = _template(name, group)
        boxes = {}
        pads = defaultdict(list)
        face = 0
        for ref, origin in rows.items():
            sku = parts[ref]['sku']
            fp = footprint(sku)
            x, y, angle = origin
            boxes[ref] = _box(fp['bounds'], origin)
            face = _FACE.get(sku, face)
            for number, px, py, rot, hole, shape, layer in fp['pads']:
                net = parts[ref]['pins'][number]
                if net:
                    dx, dy = _rotate(px, py, angle)
                    pads[net].append((x + dx, y + dy))
                    nets[net].add(key)
        for a, b in combinations(boxes, 2):
            if _separation(boxes[a], boxes[b]) < 15:
                raise ValueError(f'{name}: tight courtyards {a}/{b}')
        left, bottom, right, top = zip(*boxes.values())
        bounds = [floor(min(left)), floor(min(bottom)), ceil(max(right)), ceil(max(top))]
        # USB shell projects 1 mm past the edge. PJ-327F has a 2 mm nose
        # beyond its 12 mm body shoulder (native +230.3 mil).
        if 'C167321' in {p['sku'] for p in group}:
            bounds[1] = -167
        elif name == 'DualRangeCT':
            bounds[3] = 231
        elif face:
            bounds[3 if face == 1 else 1] += 30 * face
        elif name == 'EnvironmentalI2C':
            bounds[3] += 75
        ports = {net: tuple(sum(axis) / len(axis) for axis in zip(*points))
                 for net, points in pads.items()}
        blocks[key] = _Macro(name, rows, bounds, face, ports)
    return blocks, {n: sorted(keys) for n, keys in nets.items() if len(keys) > 1}


def _pack(blocks, order, gap):
    """An edge shelf on each side of two interior shelves and the RF bay."""
    south, north, inner_a, inner_b, radio = order
    core = blocks[radio]

    def span(row):
        return sum(blocks[k].width for k, _ in row) + max(0, len(row) - 1) * gap

    def depth(row):
        return max((blocks[k].height for k, _ in row), default=0)

    inset = 415 + gap // 2
    inner = max(span(inner_a), span(inner_b))
    width = max(2 * inset + max(span(south), span(north)),
                inner + core.width + 3 * gap)
    middle = max(core.height, depth(inner_a) + gap + depth(inner_b))
    height = max(depth(south), 400) + max(depth(north), 400) + middle + 2 * gap
    width, height = ceil(width / 10) * 10, ceil(height / 10) * 10
    base = max(depth(south), 400) + gap
    origins = {radio: (width - gap - core.box[2], base + (middle - core.height) // 2 - core.box[1], 0)}
    for shelf, row in enumerate((south, north, inner_a, inner_b)):
        if shelf < 2:
            x = (width - span(row)) // 2
        else:
            x = (width - core.width - 2 * gap - span(row) + gap) // 2
        for k, angle in row:
            block = blocks[k]
            y = (0, height - block.height, base, base + middle - block.height)[shelf]
            a, b, _, _ = _box(block.box, (0, 0, angle))
            origins[k] = x - a, y - b, angle
            x += block.width + gap
    return width, height, origins


def _links(blocks, nets, origins):
    """Manhattan minimum spanning forest between macro port centroids."""
    for net, keys in nets.items():
        points = []
        for k in keys:
            x, y, angle = origins[k]
            dx, dy = _rotate(*blocks[k].ports[net], angle)
            points.append((x + dx, y + dy))
        if len(points) == 2:
            yield net, points[0], points[1]
            continue
        tree = [points.pop()]
        while points:
            _, start, end = min((abs(a - c) + abs(b - d), (a, b), (c, d))
                                for a, b in tree for c, d in points)
            points.remove(end)
            tree.append(end)
            yield net, start, end


def _crosses(first, second):
    _, a, b = first
    _, c, d = second

    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def _solve(blocks, nets, gap):
    # WirelessEndpoint has no fitted lands and shares the controller bay.
    radio, = [k for k, b in blocks.items() if b.name == 'ESP32Controller']
    rows = [[], [], [], []]
    for key in sorted(blocks, key=lambda k: (-blocks[k].width, k)):
        block = blocks[key]
        if key == radio:
            continue
        if block.face:
            shelf = int(block.face > 0)
        elif block.name == 'EnvironmentalI2C':
            shelf = 1
        else:
            shelf = min((2, 3), key=lambda i: sum(blocks[k].width + gap for k, _ in rows[i]))
        rows[shelf].append((key, 0))

    def score():
        width, height, origins = _pack(blocks, (*rows, radio), gap)
        links = list(_links(blocks, nets, origins))
        length = sum(abs(a - c) + abs(b - d) for _, (a, b), (c, d) in links)
        signals = [link for link in links if link[0] != 'GND']
        crossings = sum(_crosses(a, b) for a, b in combinations(signals, 2) if a[0] != b[0])
        rotations = sum(int(o[2] != 0) for o in origins.values())
        cost = length + 500 * crossings + width * height / 900 + 200 * rotations
        return cost, {'length_mil': round(length, 2), 'crossings': crossings}

    # Deterministic best improvement over exchanges, interior flips and
    # transfers to the opposite edge with the outward normal preserved.
    best, metrics = score()
    for _ in range(8):
        winner = None

        def consider():
            nonlocal best, metrics, winner
            cost, stats = score()
            if cost < best:
                best, metrics, winner = cost, stats, [r.copy() for r in rows]

        for i, row in enumerate(rows):
            for a, b in combinations(range(len(row)), 2):
                row[a], row[b] = row[b], row[a]
                consider()
                row[a], row[b] = row[b], row[a]
            for a in range(len(row)):
                key, angle = row[a]
                if i >= 2:
                    row[a] = key, 180 - angle
                    consider()
                    row[a] = key, angle
                if i < 2 and blocks[key].name in ('UART0', 'PowerInputUSB', 'DualRangeCT', 'EnvironmentalI2C'):
                    continue
                other = rows[i ^ 1]
                row.pop(a)
                for b in range(len(other) + 1):
                    other.insert(b, (key, 180 - angle if i < 2 else angle))
                    consider()
                    other.pop(b)
                row.insert(a, (key, angle))
        if winner is None:
            break
        rows = winner
    return (*_pack(blocks, (*rows, radio), gap), metrics)


def _holes(width, height):
    return [[x, y] for x in (200, width - 200) for y in (200, height - 200)]


def _rf(width, parts, placements):
    # ESP32-WROOM-32U datasheet Fig. 7. Library U.FL silk centre is
    # (275.592,-235.045), r=59.06. Stop before the -354.325 pad row.
    ref, = [ref for ref, part in parts.items() if part['sku'] == 'C328062']
    x, y = placements[ref]['x'], placements[ref]['y']
    return [[x + 200, y - 300, width, y - 155]]


def _free(cut, axis, limit, obstacles):
    intervals = sorted((box[1 - axis], box[3 - axis]) for box in obstacles
                       if box[axis] <= cut <= box[axis + 2])
    start = _EDGE
    for low, high in intervals:
        if low > start:
            yield low - start
        start = max(start, high)
    if limit - _EDGE > start:
        yield limit - _EDGE - start


def _capacity(width, trace):
    # Tenths avoid losing exact integer pitches to binary rounding.
    return max(0, (round(width * 10) - 2 * round(_MARGIN * 10) + 66) // (10 * trace + 66))


def _channels(layout, boxes, links):
    """Screen the parallel channels in each orthogonal cut, one layer only.

    A tree edge crossing a cut consumes a track. For a mixed cut, reserve
    the widest crossing trace on each pitch. Count the two board-edge
    corridors separately and discard any sub-pitch slivers at the holes.
    """
    obstacles = [*boxes, *layout['keepouts']]
    obstacles.extend([x - _HOLE, y - _HOLE, x + _HOLE, y + _HOLE] for x, y in layout['holes'])
    cuts = []
    for axis, limit in enumerate((layout['height'], layout['width'])):
        # Probe macro centres and each inter-slot gap. Include the shadow
        # of the hole guards and RF corridor when subtracting blocked spans.
        events = sorted({b[i] for b in obstacles for i in (axis, axis + 2)})
        for a, b in zip(events, events[1:]):
            at = (a + b) / 2
            nets = [n for n, p, q in links if min(p[axis], q[axis]) <= at < max(p[axis], q[axis])]
            spans = list(_free(at, axis, limit, obstacles))
            signal, power = (sum(_capacity(w, trace) for w in spans) for trace in (10, 20))
            heavy = sum(n in _POWER for n in nets)
            capacity = power if heavy else signal
            ratio = len(nets) / capacity if capacity else int(bool(nets))
            cuts.append({'axis': 'xy'[axis], 'at': at, 'widths': spans,
                         'capacity_10': signal, 'capacity_20': power, 'capacity': capacity,
                         'demand': len(nets), 'power': heavy, 'utilization': ratio})
    peak = max(r['utilization'] for r in cuts)
    return {'ok': peak <= .75, 'max_utilization': peak, 'cuts': cuts, 'margin': _MARGIN,
            'clearance': 6.6, 'threshold': .75}


def _check(parts, layout, blocks, nets):
    width, height = layout['width'], layout['height']
    positions = layout['placements']
    if positions.keys() != parts.keys() or layout['holes'] != _holes(width, height):
        raise ValueError('incomplete placement or incorrect mounting holes')
    if layout['keepouts'] != _rf(width, parts, positions):
        raise ValueError('missing or displaced U.FL keepout')
    rf, = layout['keepouts']
    guards = [[x - _HOLE, y - _HOLE, x + _HOLE, y + _HOLE] for x, y in layout['holes']]
    origins, boxes, courtyards = {}, {}, {}
    for key, block in blocks.items():
        for ref, (dx, dy, local) in block.rows.items():
            pos = positions[ref]
            x, y, angle = pos['x'], pos['y'], pos['angle']
            if x != round(x, 1) or y != round(y, 1) or angle not in (0, 90, 180, 270):
                raise ValueError(f'{ref}: invalid placement grid or rotation')
            turn = (angle - local) % 360
            ox, oy = _rotate(dx, dy, turn)
            origin = round(x - ox, 1), round(y - oy, 1), turn
            if origins.setdefault(key, origin) != origin or turn not in (0, 180):
                raise ValueError(f'{key}: inconsistent macro geometry')
            sku = parts[ref]['sku']
            fp = footprint(sku)
            court = _box(fp['bounds'], (x, y, angle))
            courtyards[ref] = court
            left, low, right, high = _box(fp['copper'], (x, y, angle))
            if min(left, low, width - right, height - high) < _EDGE:
                raise ValueError(f'{ref}: copper infringes board edge')
            if any(_separation(court, g) < 12 for g in guards):
                raise ValueError(f'{ref}: mounting hole clearance')
            if sku == 'C328062':
                if angle or any(_separation([x + px - shape[1] / 2, y + py - shape[2] / 2,
                                             x + px + shape[1] / 2, y + py + shape[2] / 2], rf) < 12
                                for _, px, py, _, _, shape, _ in fp['pads']):
                    raise ValueError('invalid RF exit or pad clearance')
            elif _separation(court, rf) < 12:
                raise ValueError(f'{ref}: U.FL clearance')
        envelope = _box(block.box, origin)
        if min(*envelope[:2], width - envelope[2], height - envelope[3]) < 0:
            raise ValueError(f'{key}: outside board')
        if block.face:
            north = (block.face == 1) != bool(turn)
            if (envelope[3] != height if north else envelope[1] != 0):
                raise ValueError(f'{key}: connector does not face an edge')
        boxes[key] = envelope
    for a, b in combinations(boxes, 2):
        if _separation(boxes[a], boxes[b]) < 15:
            raise ValueError(f'{a}/{b}: insufficient macro gap')
    return _channels(layout, list(boxes.values()), list(_links(blocks, nets, origins))), courtyards


def check_layout(parts: dict, layout: dict) -> dict:
    """Rebuild channel evidence from just the board geometry and part origins."""
    return _check(parts, layout, *_macros(parts))[0]


def place(parts: dict, *, attempt: int = 0) -> dict:
    """Solve a board_parts mapping. Two bounded reroutes get wider starting lanes."""
    if type(attempt) is not int or attempt not in (0, 1, 2):
        raise ValueError('placement attempt must be 0, 1 or 2')
    blocks, nets = _macros(parts)
    rejected = []
    for expansion in range(4):
        gap = 120 + attempt * 50 + expansion * 80
        width, height, origins, score = _solve(blocks, nets, gap)
        placements = {}
        for key, (x, y, turn) in origins.items():
            for ref, (dx, dy, angle) in blocks[key].rows.items():
                rx, ry = _rotate(dx, dy, turn)
                placements[ref] = {'x': x + rx, 'y': y + ry, 'angle': (angle + turn) % 360}
        layout = {'width': width, 'height': height, 'placements': placements,
                  'holes': _holes(width, height), 'hole_keepout_radius': _HOLE,
                  'keepouts': _rf(width, parts, placements), 'attempt': attempt, 'score': score}
        channels, courtyards = _check(parts, layout, blocks, nets)
        if channels['ok']:
            channels.update(expansions=expansion, rejected_peaks=rejected, gap=gap)
            layout.update(ok=True, channels=channels, courtyards=courtyards)
            return layout
        rejected.append(channels['max_utilization'])
    raise ValueError(f'channel demand exceeds 75% after bounded expansion: {rejected}')
