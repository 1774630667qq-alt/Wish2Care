"""Reconcile the saved PCB with the M3 placement, raw DSN and projected SES."""
from __future__ import annotations

from collections import Counter
from math import ceil, cos, floor, gcd, isfinite, pi, radians, sin, tau
from pathlib import Path

from shapely import Polygon, box

from wish2care.v3.native import _bind_pads, _documents, _parts, _record_key
from . import dynamic_freerouting as router
from .gnd_continuity import _polygon
from .macro_placer import footprint


def _need(condition, message):
    if not condition:
        raise ValueError(message)


def _spacing(rows):
    # EasyEDA serializes the matrix in mil even when the UI unit is mm.
    defaults = []
    for key, rule in rows['RULE'].items():
        kind, name = _record_key(key, 'RULE', 3)
        if kind == 'SAFE' and rule['ruleState'] in ('DEFAULT', 1):
            defaults.append((name, rule['ruleContext']))
    _need(len(defaults) == 1 and defaults[0][0] == 'copperThickness1oz', 'missing unique default 1oz clearance')
    context = defaults[0][1]
    _need(context['isForAll'] == 'ALL' and not any('SAFE' in r['ruleKeyValue'] for r in rows['RULE_SELECTOR'].values()),
          'layer or object clearance override')
    layer, = context['safeSpacing']
    matrix = layer['content']
    # 4.1.126 omits the diagonal for the final two classes. The copper
    # zone participates in both row 7 and column 7 of the lower triangle.
    _need(layer['isOpen'] is True and layer['layerId'] == 1 and len(matrix) == 13 and
          all(len(row) >= i + (i < 11) for i, row in enumerate(matrix)), 'incomplete clearance matrix')
    _need(all(type(n) in (int, float) and 6 <= n < 1000 for row in matrix for n in row),
          'invalid clearance or clearance below 6 mil')
    zone = min(min(matrix[7]), *(row[7] for row in matrix[8:]))
    _need(zone >= 10, 'copper zone clearance below 10 mil')
    return {'clearance_mil': min(map(min, matrix)), 'zone_clearance_mil': zone}


def _mechanical(rows, layout, trims):
    canvas, = rows['CANVAS'].values()
    width, height = layout['width'], layout['height']
    outlines = [p for p in rows['POLY'].values() if p['layerId'] == 11]
    _need(canvas['originX'] == canvas['originY'] == 0 and canvas.get('yAxisDirection', 'up') == 'up' and
          0 < width < float('inf') and 0 < height < float('inf') and len(outlines) == 1 and
          outlines[0]['polyType'] == 'NORMAL' and _polygon(outlines[0]['path']).equals(box(0, 0, width, height)),
          'expected positive y-up PCB outline at origin')
    for kind, forbidden in {'LINE': (11, 12), 'POLY': (1, 2, 12), 'ARC': (1, 2, 11, 12),
                            'CARC': (1, 2, 11, 12), 'FILL': (1, 2, 11, 12)}.items():
        _need(not any(row['layerId'] in forbidden or row.get('polyType') == 'KEEPOUT'
                      for row in rows[kind].values()), f'unexpected board copper or outline: {kind}')

    holes = {tuple(point) for point in layout['holes']}
    _need(len(holes) == len(layout['holes']) == len(rows['PAD']) == 4 and layout['hole_keepout_radius'] == 197,
          'expected four distinct mounting holes with 197 mil protection')
    actual = set()
    for pad in rows['PAD'].values():
        hole, land = pad['hole'], pad['defaultPad']
        _need(pad['layerId'] == 12 and pad['netName'] == pad['num'] == '' and pad['plated'] is False and
              pad['padOffsetX'] == pad['padOffsetY'] == 0 and not pad['specialPad'] and
              hole['holeType'] == 'ROUND' and land['padType'] == 'ELLIPSE' and
              hole['width'] == hole['height'] == land['width'] == land['height'] == 126,
              'invalid standalone 126 mil NPTH')
        actual.add((pad['centerX'], pad['centerY']))
    _need(holes == actual, 'displaced or duplicate mounting hole')

    # The extra tenth protects the tangent distance after vertex rounding.
    radius = 197.1 / cos(pi / 32)
    offsets = [(radius * cos(tau*i/32), radius * sin(tau*i/32)) for i in range(32)]
    # The RF corridor starts inside the U.FL module. Only screw keepouts
    # should prohibit component bodies in addition to traces and copper.
    rf = ('COPPER', 'FILL', 'TRACK')
    expected = Counter()
    for x, y in holes:
        guard = Polygon([(round(x+dx, 1), round(y+dy, 1)) for dx, dy in offsets])
        expected[guard.normalize(), ('COMPONENT', *rf)] += 1
    for bounds in layout['keepouts']:
        expected[box(*bounds).normalize(), rf] += 1
    cuts = Counter()
    for layer, x, y, u, v in trims:
        _need(layer in (1, 2) and 0 <= x < u <= width and 0 <= y < v <= height and max(u-x, v-y) <= 51,
              'invalid isolated pour clearance')
        cuts[layer, box(x, y, u, v).normalize()] += 1
    for region in rows['REGION'].values():
        _need(region['regionType'] == 'PROHIBIT', 'incorrect PROHIBIT scope')
        shape = _polygon(region['path']).normalize()
        if region['layerId'] == 12:
            expected[shape, tuple(sorted(region['prohibitType']))] -= 1
        else:
            _need(region['prohibitType'] == ['COPPER'] and region['locked'], 'incorrect pour trim scope')
            cuts[region['layerId'], shape] -= 1
    _need(not any(expected.values()) and not any(cuts.values()), 'mounting or RF keepout contour or scope mismatch')
    return {'width_mil': width, 'height_mil': height, 'holes': len(holes), 'rf_keepouts': len(layout['keepouts']),
            'pour_trims': len(trims)}


def _dsn_pads(doc):
    """Index the unmodified, flat export. Pin identifiers are local to the export."""
    library = router._one(doc, 'library')
    image = router._one(library, 'image')
    place = router._one(router._one(doc, 'placement'), 'component')
    ref = router._name(router._one(place, 'place')[1])
    owners = {}
    for net in router._rows(router._one(doc, 'network'), 'net'):
        for token in router._one(net, 'pins')[1:]:
            key = router._name(token)
            _need(key not in owners, f'duplicate DSN pin assignment {key}')
            owners[key] = router._name(net[1])
    pads = {}
    for _, stack, number, x, y in router._rows(image, 'pin'):
        key = f'{ref}-{router._name(number)}'
        site = owners.pop(key, ''), float(x), float(y)
        _need(site not in pads, 'duplicate DSN pad location')
        pads[site] = stack
    _need(not owners, 'DSN net references missing pad')
    return pads, {stack[1]: stack for stack in router._rows(library, 'padstack')}


def _through_shapes(stack):
    shapes = router._rows(stack, 'shape')
    _need(len(shapes) == 2 and {s[1][1] for s in shapes} == set(router._LAYERS),
          'expected a DSN footprint hole on both layers')
    return shapes


def _hole_stack(stack, radius):
    for _, shape in _through_shapes(stack):
        _need(shape[0] == 'circle' and float(shape[2]) > 0 and
              float(shape[2]) in (n/100 for n in _hundredths(2*radius)) and
              list(map(float, shape[3:])) in ([], [0, 0]), 'incorrect DSN footprint hole geometry')


def _plated_slot(ref, pad, expected):
    # DSN carries the copper on both sides, but omits the actual drill.
    # Match each slot in footprint coordinates, even for repeated pin numbers.
    hole, land = pad['hole'], pad['defaultPad']
    _need(hole and hole['holeType'] == 'SLOT' and land['padType'] == 'OVAL' and
          pad['layerId'] == 12 and pad['plated'] is True and not pad['specialPad'] and
          pad['padOffsetX'] == pad['padOffsetY'] == 0 and
          expected == (str(pad['num']), pad['padAngle'], ['SLOT', hole['width'], hole['height']],
                       ['OVAL', land['width'], land['height']]), f'{ref}: plated slot differs from footprint')
    # The long axes of the oval land and its drill must coincide.
    turn = (hole['width'] > hole['height']) != (land['width'] > land['height'])
    _need(pad['relativeAngle'] % 180 == (90 if turn else 0), f'{ref}: rotated plated slot')


def _placements(rows, documents, layout, dsn):
    parts = _parts(rows, documents)
    _need(parts and parts.keys() == layout['placements'].keys(), 'component set differs from layout')
    _bind_pads(rows, documents, parts)
    exported, stacks = _dsn_pads(dsn)
    count = holes = 0
    for ref, part in parts.items():
        row = rows['COMPONENT'][part['id']]
        origin = layout['placements'][ref]
        _need(row['layerId'] == 1 and all(row[k] == origin[k] for k in ('x', 'y', 'angle')),
              f'{ref}: placement differs from layout')
        theta = radians(row['angle'])
        c, s = cos(theta), sin(theta)
        fp = documents['FOOTPRINT', part['footprint_uuid']]
        drills = {(x, y): (str(pin), angle, hole, land)
                  for pin, x, y, angle, hole, land, layer in footprint(part['lcsc_id'])['pads'] if layer == 12}

        def consume(u, v, net):
            x, y = row['x'] + c*u - s*v, row['y'] + s*u + c*v
            # DSN prints hundredths of a mil. Accept either neighbour at an
            # exact half step and consume each physical site once, including NC.
            for a in _hundredths(x):
                for b in _hundredths(y):
                    key = net, a/100, b/100
                    if key in exported:
                        return stacks[exported.pop(key)]
            raise ValueError(f'{ref}: missing DSN pad at ({x}, {y}) on {net!r}')

        for pad in fp['PAD'].values():
            site = pad['centerX'], pad['centerY']
            stack = consume(*site, part['pin_nets'][str(pad['num'])])
            if pad['layerId'] == 12 or pad['hole']:
                _plated_slot(ref, pad, drills.pop(site, None))
                _through_shapes(stack)
            count += 1
        _need(not drills, f'{ref}: missing plated slot')
        # Native DSN also exports unplated circular footprint cutouts as
        # unconnected pins. These have no PAD_NET or flying-probe contact.
        for fill in fp['FILL'].values():
            if fill['layerId'] != 12:
                continue
            _need(fill['netName'] == '' and fill['fillStyle'] == 'SOLID' and fill['path'],
                  'invalid non-electrical footprint hole')
            for kind, u, v, radius in fill['path']:
                _need(kind == 'CIRCLE' and 0 < radius < float('inf'), 'unsupported footprint hole')
                _hole_stack(consume(u, v, ''), radius)
                holes += 1
    _need(not exported, 'extra or duplicated DSN pads')
    return {'components': len(parts), 'dsn_pads': count, 'dsn_holes': holes}


def _hundredths(value):
    return range(ceil(value*100 - .5000001), floor(value*100 + .5000001) + 1)


def _units(value):
    """Lossless conversion to the session's integer thousandths of a mil."""
    _need(type(value) in (float, int) and isfinite(value), 'invalid copper coordinate')
    n = round(value*1000)
    _need(n/1000 == value, 'copper coordinate differs from SES precision')
    return n


def _segment(events, net, layer, width, start, end):
    # A signed endpoint on each undirected line. Adjacent collinear runs
    # cancel at their join, while overlaps, gaps and bent detours survive.
    (x, y), (u, v) = sorted((start, end))
    dx, dy = u-x, v-y
    scale = gcd(dx, dy)
    _need(scale and width > 0, 'degenerate copper line')
    direction = dx//scale, dy//scale
    key = net, layer, width, direction
    events[key, x, y] += 1
    events[key, u, v] -= 1


def _routes(rows, dsn, ses, stitches):
    names = {router._name(net[1]) for net in router._rows(router._one(dsn, 'network'), 'net')}
    via = router._one(router._one(dsn, 'structure'), 'via')[1]
    nets = router._session(ses, router._name(dsn[1]), names, via)
    expected, vias, counts = Counter(), Counter(), {}
    segments = set()
    for metal in router._copper(nets, names, via, counts):
        layer = router._LAYERS.index(metal.layer) + 1
        if metal.kind == 'via':
            if layer == 1:  # router exposes one contact on each side of a through via
                vias[metal.net, metal.geometry.x, metal.geometry.y] += 1
        else:
            a, b = metal.geometry.coords
            # FreeRouting can repeat the same branch at a junction. The
            # native importer retains one copy. Keep saved multiplicity strict.
            segments.add((metal.net, layer, metal.radius*2, *sorted((tuple(map(_units, a)), tuple(map(_units, b))))))
    for segment in segments:
        _segment(expected, *segment)
    for point in stitches:
        vias['GND', point['x'], point['y']] += 1
    saved = Counter()
    lines = 0
    for line in rows['LINE'].values():
        if line['layerId'] in (1, 2):
            _segment(saved, line['netName'], line['layerId'], line['width'],
                     (_units(line['startX']), _units(line['startY'])),
                     (_units(line['endX']), _units(line['endY'])))
            lines += 1
    _need(lines and saved == expected, 'saved copper lines differ from projected SES')
    for v in rows['VIA'].values():
        _need(v['viaType'] == 'NORMAL' and v['viaDiameter'] == 24 and v['holeDiameter'] == 12,
              'expected 24/12 mil through via')
        vias[v['netName'], v['centerX'], v['centerY']] -= 1
    _need(not any(vias.values()), 'saved vias differ from projected SES and GND stitches')
    return {'lines': lines, 'ses_lines': counts['lines'], 'vias': len(rows['VIA']),
            'ses_vias': counts['vias'], 'stitches': len(stitches)}


def verify_board(pcb: Path, layout: dict, dsn: Path, ses: Path, stitches: list, trims: list) -> dict:
    """Check persisted geometry. Routing legality and solved pours have separate gates."""
    try:
        documents = _documents(pcb)
        rows, = (rows for (kind, _), rows in documents.items() if kind == 'PCB')
        report = _mechanical(rows, layout, trims)
        report.update(_spacing(rows))
        source = router._parse(dsn.read_text('utf-8-sig'))
        report.update(_placements(rows, documents, layout, source))
        report.update(_routes(rows, source, router._parse(ses.read_text('utf-8-sig')), stitches))
        return {'ok': True, **report}
    except (KeyError, IndexError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError(f'malformed board proof input: {exc}') from exc
