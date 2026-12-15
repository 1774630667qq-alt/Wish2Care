"""Offline two-layer ground and clearance gate for saved EasyEDA 4.1 boards.

All geometry is in mil. Use the solved copper for contact, reserving the
conservative pour-clearance allowances exclusively for distance bounds.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations, product
import math
from pathlib import Path

import networkx as nx
from shapely import STRtree, get_parts, prepare, union_all
from shapely.affinity import rotate
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.base import BaseGeometry

from tools.eda_boundary.pour_clearance import _copper, _FILL_MARGIN, _PRECISION, _SAGITTA
from wish2care.pcb_projection import MIL
from wish2care.v3.copper import _pad
from wish2care.v3.native import _documents, board_from_documents

_MIN_GAP = 6.0
_STITCH_RADIUS = 12.0
_DRILL_RADIUS = 6.0


@dataclass(eq=False, slots=True)
class _Piece:
    """Core swept by a disk for analytic distances, annulus for drilled contacts."""
    kind: str
    ident: str
    net: str
    layer: int
    core: BaseGeometry
    radius: float = 0.0
    annulus: BaseGeometry | None = None

    @property
    def margin(self):
        if self.kind == 'island':
            return _FILL_MARGIN + _SAGITTA + _PRECISION
        return _SAGITTA + _PRECISION if self.kind == 'spoke' else 0.0

    def touches(self, other):
        a, ar = (self.annulus, 0) if self.annulus is not None else (self.core, self.radius)
        b, br = (other.annulus, 0) if other.annulus is not None else (other.core, other.radius)
        return a.intersects(b) or (ar + br > 0 and a.distance(b) <= ar + br)


def _land(part, record, pad):
    metal = _pad(part, pad)
    core, radius = metal.surface, 0.0
    shape = pad['defaultPad']
    if shape['padType'] == 'OVAL' or (shape['padType'] == 'RECT' and shape.get('radius')):
        w, h = shape['width']/2, shape['height']/2
        radius = min(w, h) if shape['padType'] == 'OVAL' else shape['radius']
        dx, dy = w - radius, h - radius
        x, y = metal.center.coords[0]
        if dx and dy:
            core = box(x-dx, y-dy, x+dx, y+dy)
        else:
            core = LineString([(x-dx, y-dy), (x+dx, y+dy)]) if dx or dy else metal.center
        angle = (part['angle'] + pad['padAngle']) % 180
        if angle and (dx or dy):
            core = rotate(core, angle, origin=(x, y))
    ident = f"{record['ref']}.{record['pin']}/{record['pad_id']}"
    return _Piece('pad', ident, record['net'], metal.layer, core, radius,
                  metal.surface if metal.layer == 12 else None)


def _pieces(documents, board):
    rows = documents['PCB', board.pcb_uuid]
    for kind in ('ARC', 'CARC', 'POLY'):
        if any(row['layerId'] in (1, 2, 12) for row in rows[kind].values()):
            raise ValueError(f'unsupported board copper: {kind}')
    for uid, row in rows['PAD'].items():
        # A concentric, full-diameter NPTH has no annular copper. Keep its
        # physical drill in the clearance search on both faces.
        hole, pad = row.get('hole') or {}, row['defaultPad']
        if not (row['layerId'] == 12 and row['plated'] is False and not row['netName']
                and not row['specialPad'] and row['padOffsetX'] == row['padOffsetY'] == 0
                and hole.get('holeType') == 'ROUND' and pad['padType'] == 'ELLIPSE'
                and 0 < hole['width'] == hole['height'] == pad['width'] == pad['height']):
            raise ValueError('unsupported board copper: PAD')
        yield _Piece('drill', uid, '', 12, Point(row['centerX'], row['centerY']), hole['width']/2)
    for part in board.components.values():
        footprint = documents['FOOTPRINT', part['footprint_uuid']]
        if footprint['VIA'] or any(item['layerId'] in (1, 2) for kind in ('LINE', 'ARC', 'CARC', 'POLY', 'FILL')
                                   for item in footprint[kind].values()):
            raise ValueError(f"unsupported footprint copper outside pads on {part['ref']}")
    for record in board.pad_net_records.values():
        part = board.components[record['ref']]
        pads = documents['FOOTPRINT', part['footprint_uuid']]['PAD']
        yield _land(part, record, pads[record['pad_id']])
    for track in board.tracks:
        line = LineString([(track['startX'], track['startY']), (track['endX'], track['endY'])])
        if not line.length or not 0 < track['width'] < math.inf:
            raise ValueError('invalid trace')
        yield _Piece('trace', track['id'], track['netName'], track['layerId'], line, track['width']/2)
    for via in board.vias:
        center = Point(via['centerX'], via['centerY'])
        outer, drill = via['viaDiameter']/2, via['holeDiameter']/2
        if not 0 < drill < outer < math.inf:
            raise ValueError('invalid via annulus')
        ring = center.buffer(outer, quad_segs=128).difference(center.buffer(drill, quad_segs=128))
        yield _Piece('via', via['id'], via['netName'], 12, center, outer, ring)
    for fill in board.fills:
        if fill['layerId'] in (1, 2):
            yield _Piece('fill', fill['id'], fill['netName'], fill['layerId'],
                         _polygon(fill['path']), fill['width']/2)
    if sorted(p['layer'] for p in board.pours if p['net'] == 'GND') != [1, 2]:
        raise ValueError('expected one solved GND pour per face')
    for pour in board.pours:
        if pour['layer'] not in (1, 2):
            raise ValueError('only two-layer pours are supported')
        bodies, thermals = _copper(pour['pour_fill'])
        for kind, shapes, radius in (('spoke', thermals, 5.0), ('island', bodies, 0.0)):
            for index, shape in enumerate(shapes.geoms):
                if kind == 'island':
                    prepare(shape)
                yield _Piece(kind, f"{pour['id']}/{kind}{index}", pour['net'], pour['layer'], shape, radius)


def _face(pieces, layer, graph):
    """Join same-face GND contacts and bound every potential unequal-net minimum."""
    face = [p for p in pieces if p.layer in (layer, 12)]
    tree = STRtree([p.core for p in face])
    reach = max(p.radius + p.margin for p in face)
    best = math.inf
    pair = None
    for i, a in enumerate(face):
        # The current minimum bounds the search. Still include every possible
        # contact even if an earlier pair has already shorted.
        if math.isfinite(best):
            r = reach + a.radius + a.margin + max(0.0, best)
            x, y, u, v = a.core.bounds
            candidates = sorted(tree.query(box(x-r, y-r, u+r, v+r)))
        else:
            candidates = range(i)
        for j in candidates:
            if j >= i:
                break
            b = face[j]
            if a.net and a.net == b.net:
                if a.net == 'GND' and a.touches(b):
                    graph.add_edge(a, b)
                continue
            gap = a.core.distance(b.core) - a.radius - b.radius - a.margin - b.margin
            if not math.isfinite(gap):
                raise ValueError('non-finite copper distance')
            if gap < best:
                best = gap
                pair = [[p.ident, p.net] for p in (a, b)]
    return dict(min_clearance_mil=round(best, 9) if pair else None, closest=pair,
                islands=sum(p.kind == 'island' and p.net == 'GND' for p in face),
                spokes=sum(p.kind == 'spoke' and p.net == 'GND' for p in face))


def _polygon(path):
    """Linear native board paths, before the display projection rounds to mm."""
    rings = []
    for raw in path if isinstance(path[0], list) else [path]:
        xy = [n for n in raw if n not in ('L', 'Z')]
        if len(xy) % 2 or not all(isinstance(n, (int, float)) for n in xy):
            raise ValueError('unsupported board contour')
        rings.append(list(zip(xy[::2], xy[1::2])))
    polygon = Polygon(rings[0], rings[1:])
    if not polygon.is_valid or polygon.area <= 0:
        raise ValueError('invalid board contour')
    return polygon


def _stitch_area(documents, board, pieces):
    rows = documents['PCB', board.pcb_uuid]
    outlines = [r for r in rows['POLY'].values() if r['layerId'] == 11 and r['polyType'] == 'NORMAL']
    if len(outlines) != 1:
        return None
    # A 24/12 through via needs edge setback and safe spacing on BOTH faces.
    # Circumscribe circular keepouts, including a 0.1 mil grid rounding guard.
    safe = _polygon(outlines[0]['path']).buffer(-(_STITCH_RADIUS + 12.1))
    blocks = []

    def exclude(shape, radius):
        blocks.append(shape.buffer((radius + _STITCH_RADIUS + 0.1)/math.cos(math.pi/64)))

    for p in pieces:
        if p.net != 'GND' or p.kind in ('pad', 'via'):
            exclude(p.core, p.radius + p.margin + 6.6)
    for region in board.keepouts:
        exclude(_polygon(region['path']), 6.6)
    for fill in board.fills:
        if fill['layerId'] == 12:
            for kind, x, y, radius in fill['path']:
                if kind != 'CIRCLE':
                    raise ValueError('unsupported cutout')
                exclude(Point(x, y), max(5/MIL, radius + 6.6))
    for part in board.components.values():
        angle = math.radians(part['angle'])
        for fill in documents['FOOTPRINT', part['footprint_uuid']]['FILL'].values():
            if fill['layerId'] == 12:
                for kind, x, y, radius in fill['path']:
                    if kind != 'CIRCLE':
                        raise ValueError('unsupported footprint cutout')
                    center = Point(part['x_mm']/MIL + x*math.cos(angle) - y*math.sin(angle),
                                   part['y_mm']/MIL + x*math.sin(angle) + y*math.cos(angle))
                    exclude(center, radius + 6.6)
    return safe.difference(union_all(blocks))


def _bridge(left, right, safe):
    if not left.intersects(right):
        return None
    overlap = left.intersection(right).intersection(safe)
    for patch in sorted(get_parts(overlap), key=lambda g: -g.area):
        if not patch.area:
            continue
        point = Point(*(round(n, 1) for n in patch.representative_point().coords[0]))
        if not patch.contains(point):
            continue
        ring = point.buffer(_STITCH_RADIUS).difference(point.buffer(_DRILL_RADIUS))
        if ring.intersects(left) and ring.intersects(right):
            return point
    return None


def _stitches(documents, board, pieces, groups):
    """Find a spanning forest of direct through-via repairs, without editing the file."""
    safe = _stitch_area(documents, board, pieces)
    if safe is None or safe.is_empty:
        return []
    candidates = []
    joined = nx.utils.UnionFind(range(len(groups)))
    contacts = []
    for group in groups:
        lands = [p for p in pieces if p in group and p.kind in ('island', 'fill', 'trace')]
        contacts.append([(p.layer, p.core.buffer(p.radius) if p.radius else p.core)
                         for p in sorted(lands, key=lambda p: p.kind != 'island')])
    for i, j in combinations(range(len(groups)), 2):
        if joined[i] == joined[j]:
            continue
        for (a, left), (b, right) in product(contacts[i], contacts[j]):
            if a == b:
                continue
            point = _bridge(left, right, safe)
            if point is not None:
                candidates.append([point.x, point.y])
                joined.union(i, j)
                safe = safe.difference(point.buffer(2*_STITCH_RADIUS + 6.8))
                break
    return candidates


def audit_ground(path: Path) -> dict:
    """Measure a saved board. Components count distinct groups containing GND pads."""
    documents = _documents(path)
    try:
        board = board_from_documents(documents)
    except KeyError as exc:
        raise ValueError(f'incomplete native PCB references or POURED results: {exc}') from exc
    pieces = list(_pieces(documents, board))
    graph = nx.Graph()
    graph.add_nodes_from(p for p in pieces if p.net == 'GND')
    layers = {str(layer): _face(pieces, layer, graph) for layer in (1, 2)}
    groups = sorted(nx.connected_components(graph), key=lambda group: (
        -sum(p.kind == 'pad' for p in group), -sum(p.core.area for p in group if p.kind == 'island')))
    counts = [sum(p.kind == 'pad' for p in group) for group in groups]
    components = sum(n > 0 for n in counts)
    main = groups[0] if components else set()
    floating = [p.ident for p in graph if p.kind == 'island' and p not in main]
    gaps = [m['min_clearance_mil'] for m in layers.values() if m['min_clearance_mil'] is not None]
    candidates = _stitches(documents, board, pieces, groups) if components and len(groups) > 1 else []
    # A sliver beside a clearance arc may not admit a 24/12 via. Only trim
    # disconnected pour material, never a pad, trace or a split return path.
    trims = []
    if components == 1 and not candidates:
        for group in groups[1:]:
            if any(p.kind != 'island' for p in group):
                continue
            for p in group:
                x, y, u, v = p.core.bounds
                if u - x < 48 and v - y < 48:
                    trims.append([p.layer, math.floor(x)-1, math.floor(y)-1, math.ceil(u)+1, math.ceil(v)+1])
    return dict(ok=components == 1 and len(groups) == 1 and all(gap >= _MIN_GAP for gap in gaps),
                components=components, pads=sum(counts), copper_components=len(groups),
                floating_islands=len(floating), floating_ids=floating, layers=layers,
                min_clearance_mil=min(gaps, default=None), stitch_candidates=candidates, trim_candidates=sorted(trims))
