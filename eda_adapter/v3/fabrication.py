"""Offline G06 reconciliation of native EasyEDA 4.1 metric manufacturing exports."""
from __future__ import annotations

from collections import Counter, defaultdict
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
import math
from pathlib import Path
import re
from zipfile import BadZipFile
import zlib

from tools.eda_boundary.release_assets import _LIPS, _extrema, _gerber_members, _strokes
from .macro_placer import _rotate


_MM = 100_000  # integer coordinates in the native %FSLAX45Y45*% plot
_MIL = 2540
_PNP_TOLERANCE = .020  # .001 mm resolution, half a step is .01969 mil
_MOUNT_DIAMETER = 126 * _MIL
_LAYERS = {'GTL': 'Top', 'GBL': 'Bottom', 'GTO': 'TopSilkscreen', 'GBO': 'BottomSilkscreen',
           'GTS': 'TopSolderMask', 'GBS': 'BottomSolderMask', 'GTP': 'TopPasteMask', 'GKO': 'BoardOutline'}
_PLOT = re.compile(r'G0([123])X(-?\d+)Y(-?\d+)(?:I(-?\d+)J(-?\d+))?D0([123])\*')
_DECIMAL = r'\d+(?:\.\d+)?'
_HIT = re.compile(rf'X({_DECIMAL})Y({_DECIMAL})(?:G85X({_DECIMAL})Y({_DECIMAL}))?')


def _require(valid, message):
    if not valid:
        raise ValueError(message)


def _rows(raw):
    # The native files named .csv are BOM-marked UTF-16 tab-separated tables.
    _require(raw.startswith((b'\xff\xfe', b'\xfe\xff')), 'missing UTF-16 byte order mark')
    reader = csv.DictReader(StringIO(raw.decode('utf-16'), newline=''), delimiter='\t', strict=True)
    fields = reader.fieldnames
    _require(fields and all(fields) and len(set(fields)) == len(fields), 'ambiguous table header')
    for row in reader:
        _require(None not in row and None not in row.values(), f'incomplete row {reader.line_num}')
        yield row


def _bom(raw, parts):
    bom = {}
    for row in _rows(raw):
        refs = [r.strip() for r in row['Designator'].split(',')]
        _require(str(len(refs)) == row['Quantity'], 'BOM quantity mismatch')
        sku = row['Supplier Part']
        _require(row['Supplier'] == 'LCSC' and re.fullmatch(r'C\d+', sku) and row['Footprint'],
                 'invalid BOM identity')
        for ref in refs:
            _require(ref not in bom and ref in parts and parts[ref]['sku'] == sku,
                     f'BOM duplicate, unexpected or wrong SKU: {ref}')
            bom[ref] = row
    _require(bom and bom.keys() == parts.keys(), 'incomplete BOM')
    return bom


def _origin(ref, x, y, angle, layer, layout, tolerance):
    pos = layout['placements'][ref]
    _require(layer == 'T' and (angle - pos['angle']) % 360 == 0
             and 0 < x < layout['width'] and 0 < y < layout['height']
             and abs(x - pos['x']) <= tolerance and abs(y - pos['y']) <= tolerance,
             f'{ref}: side, angle or origin mismatch')


def _point(row, prefix):
    coords = []
    for axis in (' X', ' Y'):
        text = row[prefix + axis]
        _require(re.fullmatch(_DECIMAL + 'mm', text), f'invalid {prefix} coordinate')
        coords.append(float(text[:-2]) / .0254)
    return tuple(coords)


def _placements(raw, bom, layout):
    placed = {}
    for row in _rows(raw):
        ref = row['Designator']
        _require(ref in bom and ref not in placed and row['Device'] and row['SMD'] in ('Yes', 'No')
                 and all(row[k] == bom[ref][k] for k in ('Footprint', 'Supplier', 'Comment', 'Value')),
                 f'{ref}: PnP duplicate or inconsistent with BOM')
        # Device may be a library alias. An explicit LCSC suffix still identifies the fitted part.
        if sku := re.search(r'_(C[0-9]+)$', row['Device']):
            _require(sku[1] == bom[ref]['Supplier Part'], f'{ref}: PnP device SKU differs from BOM')
        _origin(ref, *_point(row, 'Ref'), float(row['Rotation']), row['Layer'], layout, _PNP_TOLERANCE)
        placed[ref] = (int(row['Pins']), row['SMD'] == 'Yes', _point(row, 'Pad'), _point(row, 'Mid'))
    _require(placed.keys() == bom.keys() == layout['placements'].keys(), 'incomplete placements')
    return placed


def _probe(raw, parts, layout, placed):
    data = json.loads(raw)
    _require(data['lengthUnit'] == 'mil' and data['components']['fields'] == [
        'COMPONENT_NO', 'COMPONENT_NAME', 'LAYER', 'X_COORDINATE', 'Y_COORDINATE', 'ANGLE']
        and data['pins']['fields'] == ['PIN_NO', 'PIN_NAME', 'PIN_X', 'PIN_Y', 'LAYER', 'PIN_TYPE', 'NET_NAME',
                                       'NET_TYPE', 'PAD_SHAPE', 'PAD_SIZEX', 'PAD_SIZEY', 'HOLE_SIZE', 'HOLE_LEN', 'PAD_ANGLE'],
        'unknown flying probe format')
    seen = set()
    for _, ref, side, x, y, angle in data['components']['rows']:
        _require(ref in parts and ref not in seen, f'{ref}: invalid probe component')
        _origin(ref, x, y, angle, side, layout, .001)
        seen.add(ref)
    _require(seen == parts.keys(), 'incomplete probe components')

    # The tester aliases long nets and NC lands to NET_n. Compare connectivity
    # in both directions so neither aliasing nor a split net can hide a mismatch.
    aliases, inverse, lands = {}, {}, defaultdict(dict)
    opposite_side = set()
    plated = {}
    for _, label, x, y, side, kind, net, _, shape, w, h, bore, length, angle in data['pins']['rows']:
        _require(isinstance(label, str), 'invalid probe pin name')
        ref, pin = label.rsplit('_', 1)
        expected = parts[ref]['pins'][pin] or (ref, pin)
        _require(side == 'T' and kind in ('SMD', 'DIP') and (net == expected or re.fullmatch(r'NET_\d+', net))
                 and aliases.setdefault(expected, net) == net and inverse.setdefault(net, expected) == expected,
                 f'{label}: probe net or side mismatch')
        # A plated slot appears once per copper side with identical coordinates.
        key = (x, y)
        value = (pin, kind)
        if key in lands[ref]:
            _require(kind == 'DIP' and lands[ref][key] == value and key not in opposite_side,
                     f'{label}: duplicate probe land')
            opposite_side.add(key)
        lands[ref][key] = value
        if kind == 'DIP':
            _require(0 < bore <= length, f'{label}: invalid probe hole')
            # G85 specifies the tool centre travel, excluding the two end radii.
            # The oval land's major axis rotates with the footprint.
            span = round((length - bore) * _MIL)
            _require(not span or (shape == 'O' and w != h and angle % 90 == 0), f'{label}: unknown slot axis')
            horizontal = (w > h) != (angle % 180 == 90)
            signature = (round(bore * _MIL), span if horizontal else 0, 0 if horizontal else span)
            point = round(x * _MIL), round(y * _MIL)
            _require(plated.setdefault(point, signature) == signature, f'{label}: probe hole mismatch')
        else:
            _require(bore == length == 0, f'{label}: drilled SMD land')
    pads = set()
    for ref, (count, smd, pad, mid) in placed.items():
        sites = lands[ref]
        pins = parts[ref]['pins']
        _require(len(sites) == count and {p for p, _ in sites.values()} == pins.keys()
                 and smd == all(k == 'SMD' for _, k in sites.values())
                 and any(math.dist(pad, point) <= .029 for point, (pin, _) in sites.items() if pin == '1' or '1' not in pins),
                 f'{ref}: pnp.csv/probe pad mismatch')
        # Mid is the centre of the pad-centre bounds, including mechanical lands.
        # Asymmetric footprints can place it off the component's Ref origin.
        for coord, axis, limit in zip(mid, zip(*sites), (layout['width'], layout['height'])):
            _require(0 < coord < limit and abs(coord - (min(axis) + max(axis)) / 2) <= _PNP_TOLERANCE,
                     f'{ref}: pnp.csv Mid differs from probe pad bounds')
        for x, y in sites:
            point = round(x * _MIL), round(y * _MIL)
            _require(point not in pads, f'{ref}: overlapping pad centres')
            pads.add(point)
    _require(len(opposite_side) == len(plated), 'incomplete through-hole probe coverage')
    return pads, plated


def _outline(raw, size):
    w, h = size
    corners = [(0, 0), (0, h), (w, h), (w, 0), (0, 0)]
    edges = {frozenset(pair) for pair in zip(corners, corners[1:])}
    for _, a, b, arc, width, clear in _strokes(raw, 'BoardOutline'):
        edge = frozenset((a, b))
        _require(edge in edges and not arc and width and not clear, 'GKO differs from board rectangle')
        edges.remove(edge)
    _require(not edges, 'open board outline')


# Use the same local 10 mil connector strokes as R6, at the fitted pose.
# The PJ-327F shoulder is only 0.7 mil inside the edge in the M3 placement.
_MATING = {sku: tuple(shapes.values()) for sku, _, _, shapes in _LIPS.values()}
_MATING['C128989'] += ([-124, 230.3, 'L', 127.9, 230.3], [127.9, 230.3, 'L', 127.9, 198.1],
                       [-124, 230.3, 'L', -124, 176.4])


def _mating_strokes(parts, layout):
    allowed = set()
    for ref, part in parts.items():
        for shape in _MATING.get(part['sku'], ()):
            pose = layout['placements'][ref]
            ends = []
            for x, y in (shape[:2], shape[-2:]):
                dx, dy = _rotate(x, y, int(pose['angle']) % 360)
                ends.append((round((pose['x'] + dx) * _MIL), round((pose['y'] + dy) * _MIL)))
            allowed.add(tuple(sorted(ends)))
    return allowed


def _silk(raw, layer, size, allowed):
    count = 0
    for section, a, b, arc, width, clear in _strokes(raw, layer):
        if any(min(x, y, size[0] - x, size[1] - y) < width / 2 for x, y in _extrema(a, b, arc)):
            key = tuple(sorted((a, b)))
            _require(layer == 'TopSilkscreen' and section == 'PolygonModel' and not (arc or clear)
                     and width == 10 * _MIL and key in allowed, 'silk outside board')
            allowed.remove(key)
        count += not clear
    return count


def _plot(raw, suffix, size, mounts):
    """Read native copper, mask and stencil plots, including flashed and polygon lands."""
    lines = raw.decode('ascii').strip().splitlines()
    _require(lines[0] == f'G04 Layer: {_LAYERS[suffix]}Layer*' and lines[-1] == 'M02*'
             and lines.count('%FSLAX45Y45*%') == lines.count('%MOMM*%') == 1, f'{suffix}: plot header')
    apertures, flashes, counts = {}, defaultdict(set), Counter()
    aperture = section = prev = region = None
    for line in lines[:-1]:
        if not line or line in ('%FSLAX45Y45*%', '%MOMM*%', 'G75*'):
            continue
        if line.startswith('G04 ') and line.endswith('*') and line.count('*') == 1:
            if line.endswith(' Start*'):
                section = line.split()[1]
            elif line.endswith(' End*'):
                section = None
            continue
        if line.startswith('%AMRoundRect*') and line.endswith('*%'):
            continue
        if m := re.fullmatch(r'%ADD(\d+)(C|R|O|RoundRect),([\d.X-]+)\*%', line):
            dims = [float(v) for v in m[3].split('X')]
            _require(m[1] not in apertures and len(dims) == {'C': 1, 'O': 2, 'R': 2, 'RoundRect': 5}[m[2]]
                     and dims[0] > 0 and (m[2] == 'RoundRect' or min(dims) > 0), 'bad aperture')
            apertures[m[1]] = round(dims[0] * _MM) if m[2] == 'C' else None
            continue
        if m := re.fullmatch(r'G54D(\d+)\*', line):
            aperture = m[1]
            _require(aperture in apertures, 'undefined aperture')
            continue
        if line == 'G36*':
            _require(region is None, 'nested region')
            region, prev = [], None
            continue
        if line == 'G37*':
            _require(region and len(region) >= 3 and region[0] == region[-1], 'open or empty region')
            counts['regions'] += 1
            region = prev = None
            continue
        m = _PLOT.fullmatch(line)
        _require(m and (m[1] == '1') == (m[4] is None), f'{suffix}: invalid plot command')
        point = int(m[2]), int(m[3])
        x, y = point
        _require(0 <= x <= size[0] and 0 <= y <= size[1], f'{suffix}: out of bounds')
        if m[6] == '3':
            _require(aperture and region is None and point not in flashes[section], 'invalid flash')
            if point in mounts:
                # Standalone NPTH pads flash at drill size on copper and open
                # the mask by 2 mil per edge. They have no stencil or probe pin.
                expansion = 4 * _MIL if suffix in ('GTS', 'GBS') else 0
                _require(section == 'Pad' and suffix != 'GTP' and apertures[aperture] == _MOUNT_DIAMETER + expansion,
                         f'{suffix}: invalid mounting hole aperture')
            flashes[section].add(point)
            counts['flashes'] += 1
        elif m[6] == '1':
            _require(prev and (region is not None or aperture), 'draw without origin or aperture')
            if m[4] is not None:
                for x, y in _extrema(prev, point, (int(m[4]), int(m[5]), m[1] == '3')):
                    _require(0 <= x <= size[0] and 0 <= y <= size[1], f'{suffix}: arc outside board')
            counts['draws'] += 1
        if region is not None:
            region.append(point)
        prev = point
    _require(region is None and (counts or suffix == 'GBS'), f'{suffix}: empty or truncated plot')
    if suffix in ('GTL', 'GBL'):
        _require(counts['regions'] and flashes['Via'], f'{suffix}: missing copper pour or vias')
    if suffix != 'GTP':
        _require(mounts <= flashes['Pad'], f'{suffix}: missing mounting hole aperture')
        flashes['Pad'].difference_update(mounts)
    return counts, flashes


def _drill(raw, layer, size):
    lines = raw.decode('ascii').strip().splitlines()
    kind = 'NON_PLATED' if layer.startswith('NPTH') else 'PLATED'
    _require(lines[:2] == [';TYPE=' + kind, ';Layer: ' + layer], 'wrong drill type')
    commands = [line for line in lines if line and not line.startswith(';')]
    end = commands.index('%')
    _require(commands[:2] == ['M48', 'METRIC,LZ,0000.00000'] and commands[end+1:end+3] == ['G05', 'G90']
             and commands[-1] == 'M30', 'invalid drill program')
    tools, hits, diameter = {}, {}, None
    for cmd in commands[2:end]:
        tool = re.fullmatch(rf'(T\d+)C({_DECIMAL})', cmd)
        _require(tool and tool[1] not in tools and float(tool[2]) > 0, 'invalid drill tool')
        tools[tool[1]] = round(float(tool[2]) * _MM)
    for cmd in commands[end+3:-1]:
        if cmd in tools:
            diameter = tools[cmd]
            continue
        hit = _HIT.fullmatch(cmd)
        _require(hit and diameter, 'malformed drill hit')
        x, y, x2, y2 = hit.groups()
        a, b = [(round(float(u) * _MM), round(float(v) * _MM)) for u, v in ((x, y), (x2 or x, y2 or y))]
        for u, v in (a, b):
            _require(min(u, v, size[0]-u, size[1]-v) >= diameter/2, 'drill outside board')
        centre = ((a[0]+b[0])//2, (a[1]+b[1])//2)
        _require(centre not in hits, 'duplicate drill hit')
        hits[centre] = (diameter, a, b)
    _require(hits, 'empty drill program')
    return hits


def _match(actual, expected, label):
    # Gerber and probe use independent rounding at the last decimal place.
    _require(len(actual) == len(expected), f'{label}: wrong land count')
    if actual == expected:
        return {}
    rounded = {}
    unmatched = actual - expected
    for x, y in expected - actual:
        near = [(x+i, y+j) for i in (-1, 0, 1) for j in (-1, 0, 1) if (x+i, y+j) in unmatched]
        _require(len(near) == 1, f'{label}: missing or ambiguous land at {x},{y}')
        unmatched.remove(near[0])
        rounded[x, y] = near[0]
    return rounded


def _mount_pads(layout, drills):
    # R6 used board cutouts. M3 uses four standalone NPTH pads inside keepouts.
    _require(len(drills) >= 4, 'missing mounting holes')
    if 'hole_keepout_radius' in layout:
        centres = {(round(x * _MIL), round(y * _MIL)) for x, y in layout['holes']}
        _require(len(centres) == len(layout['holes']) == 4 and
                 all(drills.get(p) == (_MOUNT_DIAMETER, p, p) for p in centres), 'invalid mounting drill')
        return centres
    for x, y in layout.get('holes', ()):
        _require(any(a == b and math.dist((x*_MIL, y*_MIL), hit) <= 2 for hit, (_, a, b) in drills.items()),
                 'missing mounting hole')
    return set()


def _gerber(raw, parts, layout, placed):
    errors = []
    members = _gerber_members(BytesIO(raw), errors)
    _require(not errors, ', '.join(errors))
    plots = {f'Gerber_{layer}Layer.{suffix}': suffix for suffix, layer in _LAYERS.items()}
    drills = {f'Drill_{name}.DRL': name for name in ('PTH_Through', 'PTH_Through_Via', 'NPTH_Through')}
    extras = members.keys() - plots.keys() - drills.keys() - {'FlyingProbeTesting.json', 'Gerber_DocumentLayer.GDL',
                                                            'Gerber_DrillDrawingLayer.GDD', 'PCB下单必读.txt'}
    _require(not extras, f'unexpected fabrication layer: {sorted(extras)[:1]}')
    size = tuple(round(layout[axis] * _MIL) for axis in ('width', 'height'))
    pads, plated = _probe(members['FlyingProbeTesting.json'], parts, layout, placed)
    # With only SMD devices, the via file alone can account for every plated hit.
    if not plated and 'hole_keepout_radius' in layout and 'Drill_PTH_Through.DRL' not in members:
        del drills['Drill_PTH_Through.DRL']
    holes = {layer: _drill(members[name], layer, size) for name, layer in drills.items()}
    mounts = _mount_pads(layout, holes['NPTH_Through'])
    vias = holes['PTH_Through_Via']
    _require(all(a == b for _, a, b in vias.values()), 'invalid via drill')
    if 'PTH_Through' in holes:
        through = holes['PTH_Through']
        _require(vias.items() <= through.items(), 'via drill mismatch')
        rounded = _match(through.keys() - vias.keys(), plated.keys(), 'plated drills')
        for point, (bore, dx, dy) in plated.items():
            diameter, a, b = through[rounded.get(point, point)]
            _require(diameter == bore and abs(abs(a[0] - b[0]) - dx) <= 1 and abs(abs(a[1] - b[1]) - dy) <= 1,
                     f'plated drill geometry differs from probe at {point}')
    counts, copper = {}, {}
    for name, suffix in plots.items():
        data = members[name]
        if suffix == 'GKO':
            _outline(data, size)
        elif suffix in ('GTO', 'GBO'):
            counts[suffix] = _silk(data, _LAYERS[suffix], size, _mating_strokes(parts, layout) if suffix == 'GTO' else set())
            _require(suffix == 'GBO' or counts[suffix], 'missing assembly silk')
        else:
            stats, flashes = _plot(data, suffix, size, mounts)
            counts[suffix] = dict(stats)
            if suffix in ('GTL', 'GBL'):
                copper[suffix] = flashes
            if suffix == 'GTP':
                _require(stats['regions'] + stats['flashes'] >= len(pads) - len(plated),
                         'incomplete top paste apertures')
            else:
                _match(flashes['Pad'], pads if suffix in ('GTL', 'GTS') else plated.keys(), suffix)
    for suffix, flashes in copper.items():
        _match(flashes['Via'], vias.keys(), suffix + ' via')
    return {'layers': 2, 'outline_mm': [n/_MM for n in size], 'plots': counts,
            'drills': {name: len(hits) for name, hits in holes.items()}, 'probe_pads': len(pads)}


def manufacturing(folder: Path, parts: dict, layout: dict) -> dict:
    """Return a portable receipt for the exact bytes checked. Invalid exports fail closed."""
    receipt = {'ok': False, 'components': 0, 'sha256': {}, 'errors': []}
    try:
        files = {}
        for name in ('bom.csv', 'pnp.csv', 'gerber.zip'):
            files[name] = (folder / name).read_bytes()
            receipt['sha256'][name] = sha256(files[name]).hexdigest()
        name = 'bom.csv'
        bom = _bom(files[name], parts)
        receipt['components'] = len(bom)
        receipt['skus'] = dict(sorted(Counter(row['Supplier Part'] for row in bom.values()).items()))
        name = 'pnp.csv'
        placed = _placements(files[name], bom, layout)
        receipt['placements'] = len(placed)
        name = 'gerber.zip'
        receipt['gerber'] = _gerber(files[name], parts, layout, placed)
        receipt['ok'] = True
    except (OSError, BadZipFile, EOFError, zlib.error, RuntimeError, csv.Error, ValueError, TypeError,
            KeyError, IndexError, OverflowError) as exc:
        receipt['errors'].append(f'{name}: {str(exc)[:200]}')
    return receipt
