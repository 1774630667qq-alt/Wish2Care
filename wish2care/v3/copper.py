"""First-order DC star reduction of two-sided EasyEDA 4.1 copper.

All contact geometry is in mil. A LINE or thermal is split along its centre
line at physical contacts. Pads are equipotential, plated lands bridge sides,
and only a traversal of a via barrel costs 1 mOhm. Each contact to a solved
island costs a 0.5 mOhm sheet allowance. The reduction uses shortest paths,
so it does not model current sharing, spreading or distributed return fields.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from itertools import pairwise
import math

import networkx as nx
from shapely import STRtree, prepare
from shapely.affinity import rotate, translate
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import nearest_points

from tools.eda_boundary.pour_clearance import _copper
from ..pcb_projection import MIL
from .native import NativeBoard

_SHEET_OHM = 1.724e-8 / 35e-6  # 25 C, one ounce outer copper
_VIA_OHM = 0.001
_ISLAND_OHM = 0.0005


@dataclass
class _Metal:
    layer: int
    surface: Polygon
    center: Point | None = None  # pad or via
    line: LineString | None = None
    width: float = 0.0
    thermal: bool = False

    @property
    def island(self):
        return self.center is None and self.line is None


def _oval(x, y, w, h):
    radius = min(w, h) / 2
    dx, dy = w/2 - radius, h/2 - radius
    axis = LineString([(x-dx, y-dy), (x+dx, y+dy)]) if dx or dy else Point(x, y)
    return axis.buffer(radius)


def _polygon(path):
    """Straight-sided native copper, kept in mil without display rounding."""
    rings = []
    for contour in path if path and isinstance(path[0], list) else (path,):
        coords = [n for n in contour if n not in ('L', 'Z')]
        if (len(coords) < 6 or len(coords) % 2
                or not all(type(n) in (float, int) and math.isfinite(n) for n in coords)):
            raise ValueError('unsupported copper polygon')
        rings.append(list(zip(coords[::2], coords[1::2])))
    surface = Polygon(rings[0], rings[1:])
    if not surface.is_valid or not surface.area:
        raise ValueError('invalid copper polygon')
    return surface


def _surface(x, y, shape, angle, kind):
    w, h = shape['width'], shape['height']
    if not all(math.isfinite(d) and d > 0 for d in (w, h)):
        raise ValueError('invalid pad dimensions')
    angle %= 180
    if angle == 90:
        w, h, angle = h, w, 0
    if kind == 'RECT':
        radius = shape.get('radius', 0)
        if not 0 <= radius <= min(w, h)/2:
            raise ValueError('invalid pad corner radius')
        if radius == min(w, h)/2:
            geom = _oval(x, y, w, h)
        else:
            dx, dy = w/2 - radius, h/2 - radius
            geom = box(x-dx, y-dy, x+dx, y+dy)
            if radius:
                geom = geom.buffer(radius)
    elif kind in ('OVAL', 'SLOT'):
        geom = _oval(x, y, w, h)
    else:
        raise ValueError(f'unsupported native pad shape {kind}')
    return rotate(geom, angle, origin=(x, y)) if angle else geom


def _pad(part, pad):
    """Apply a top-side footprint transform once, then the local land and drill angles."""
    shape = pad['defaultPad']
    angle = part['angle']
    if part['layer'] != 1 or pad['layerId'] not in (1, 12) or pad['specialPad']:
        raise ValueError('unsupported native pad transform')
    theta = math.radians(angle)
    u, v = pad['centerX'], pad['centerY']
    x = round(part['x_mm']/MIL + math.cos(theta)*u - math.sin(theta)*v, 6)
    y = round(part['y_mm']/MIL + math.sin(theta)*u + math.cos(theta)*v, 6)
    rotation = angle + pad['padAngle']
    if not all(math.isfinite(n) for n in (x, y, rotation)):
        raise ValueError('invalid pad transform')
    if shape['padType'] == 'POLYGON':
        # Native 4.1 stores vertices in footprint space (e.g. C255316.4),
        # so rotate around the local land origin before moving it to the PCB.
        surface = _polygon(shape['path'])
        if rotation:
            surface = rotate(surface, rotation, origin=(u, v))
        surface = translate(surface, x-u, y-v)
    else:
        surface = _surface(x, y, shape, rotation, shape['padType'])
    if pad['layerId'] == 12:
        hole = pad['hole']
        if not pad['plated'] or not hole or pad['padOffsetX'] or pad['padOffsetY']:
            raise ValueError('unsupported through pad')
        drill = _surface(x, y, hole, rotation + pad['relativeAngle'], hole['holeType'])
        if not surface.contains_properly(drill):
            raise ValueError('drill outside plated land')
        surface = surface.difference(drill)
    return _Metal(pad['layerId'], surface, Point(x, y))


def _trace(layer, line, width, thermal=False):
    if not math.isfinite(width) or width <= 0 or not line.length:
        raise ValueError('invalid copper segment')
    return _Metal(layer, line.buffer(width/2), line=line, width=width, thermal=thermal)


def _contacts(graph, metals):
    """Build a contact graph, with separate electrical nodes along each trace."""
    taps = defaultdict(dict)

    def tap(i, point):
        line = metals[i].line
        if line is None:
            return i
        distance = line.project(point)
        return taps[i].setdefault(distance, (i, distance))

    for layer in (1, 2):
        ids = [i for i, metal in enumerate(metals) if metal.layer in (layer, 12)]
        surfaces = [metals[i].surface for i in ids]
        tree = STRtree(surfaces)
        # Test actual stroked shapes, including holes, before projecting contacts.
        for n, surface in enumerate(surfaces):
            i = ids[n]
            a = metals[i]
            # Islands come last, so each expensive polygon predicate is run
            # only once, with the prepared island as its first operand.
            for m in sorted(tree.query(surface)):
                if m >= n or not surface.intersects(surfaces[m]):
                    continue
                j = ids[m]
                b = metals[j]
                if a.line is not None and b.line is not None:
                    pa, pb = nearest_points(a.line, b.line)
                elif a.island and b.line is not None:
                    pa, pb = nearest_points(a.surface, b.line)
                else:
                    pa, pb = b.center, a.center
                graph.add_edge(tap(i, pa), tap(j, pb), ohm=_ISLAND_OHM if a.island else 0.0,
                               pour=a.island)

    for i, contacts in taps.items():
        trace = metals[i]
        for (s, u), (t, v) in pairwise(sorted(contacts.items())):
            graph.add_edge(u, v, ohm=_SHEET_OHM * (t-s) / trace.width,
                           length_mm=(t-s) * MIL, pour=trace.thermal)


def _star(graph, pads, metals):
    """Choose the largest reached island, else split a central trace span.

    Two resistance sweeps locate a long terminal path (exact diameter on a
    tree). Split at half the path resistance, or at the centre of a nearby
    span if the midpoint is a junction or lies in a discrete via barrel.
    """
    distances = nx.single_source_dijkstra_path_length(graph, pads[0], weight='ohm')
    islands = [i for i, metal in enumerate(metals) if metal.island and i in distances]
    if islands:
        return max(islands, key=lambda i: metals[i].surface.area)
    far = max(pads, key=distances.get)
    distances, paths = nx.single_source_dijkstra(graph, far, weight='ohm')
    end = max(pads, key=distances.get)
    spans = [(u, v) for u, v in pairwise(paths[end]) if 'length_mm' in graph[u][v]]
    if not spans:  # Directly overlapping lands or a barrel alone.
        return far
    halfway = distances[end]/2
    u, v = min(spans, key=lambda e: max(distances[e[0]] - halfway, halfway - distances[e[1]], 0.0))
    edge = graph[u][v]
    fraction = (halfway - distances[u]) / edge['ohm'] if distances[u] < halfway < distances[v] else 0.5
    for node, share in ((u, fraction), (v, 1 - fraction)):
        graph.add_edge('star', node, ohm=edge['ohm'] * share,
                       length_mm=edge['length_mm'] * share, pour=edge['pour'])
    return 'star'


def _route(terminals, traces, vias, islands):
    graph = nx.Graph()
    metals = [metal for metal, _ in terminals]
    graph.add_nodes_from(range(len(metals)))
    for via in sorted(vias, key=lambda v: (v['centerX'], v['centerY'])):
        center = Point(via['centerX'], via['centerY'])
        annulus = center.buffer(via['viaDiameter']/2).difference(center.buffer(via['holeDiameter']/2))
        graph.add_edge(len(metals), len(metals)+1, ohm=_VIA_OHM, via=True)
        metals.extend(_Metal(layer, annulus, center) for layer in (1, 2))
    metals.extend(sorted(traces, key=lambda t: (t.layer, tuple(t.line.coords), t.width, t.thermal)))
    metals.extend(sorted(islands, key=lambda t: (t.layer, t.surface.bounds)))
    _contacts(graph, metals)

    # An island with only one terminal is an open. Preserve a still-connected
    # subcircuit after a cut, breaking equal-size ties by physical pad order.
    groups = [sorted(i for i in group if isinstance(i, int) and i < len(terminals))
              for group in nx.connected_components(graph)]
    pads = max(groups, key=len)
    if len(pads) < 2:
        return
    star = _star(graph, pads, metals)
    paths = nx.single_source_dijkstra_path(graph, star, weight='ohm')
    for pad in pads:
        _, row = terminals[pad]
        edges = [graph[u][v] for u, v in pairwise(paths[pad])]
        row.update(ohm=math.fsum(e['ohm'] for e in edges),
                   length_mm=math.fsum(e.get('length_mm', 0.0) for e in edges),
                   vias=sum(e.get('via', False) for e in edges),
                   pour=any(e.get('pour') for e in edges))


def extract_copper(documents: dict, board: NativeBoard) -> list[dict]:
    """Return one series branch per physical pad, with None for NC or open."""
    rows = documents['PCB', board.pcb_uuid]
    if any(row['layerId'] in (1, 2) for kind in ('ARC', 'CARC') for row in rows[kind].values()):
        raise ValueError('unsupported copper arc')
    footprints = {uid: doc['PAD'] for (kind, uid), doc in documents.items() if kind == 'FOOTPRINT'}
    terminals, traces, vias, islands = (defaultdict(list) for _ in range(4))
    for record in board.pad_net_records.values():
        ref, pin, net = record['ref'], record['pin'], record['net']
        part = board.components[ref]
        pad = footprints[part['footprint_uuid']][record['pad_id']]
        metal = _pad(part, pad)
        row = dict(ref=ref, pin=pin, pad_id=record['pad_id'], net=net,
                   x_mm=metal.center.x * MIL, y_mm=metal.center.y * MIL,
                   ohm=None, length_mm=0.0, vias=0, pour=False)
        terminals[net].append((metal, row))
    for track in board.tracks:
        line = LineString([(track['startX'], track['startY']), (track['endX'], track['endY'])])
        traces[track['netName']].append(_trace(track['layerId'], line, track['width']))
    for via in board.vias:
        vias[via['netName']].append(via)
    for fill in board.fills:
        if fill['layerId'] in (1, 2):
            if fill['fillStyle'] not in (0, 'SOLID') or fill['width']:
                raise ValueError('unsupported copper fill')
            islands[fill['net']].append(_Metal(fill['layerId'], _polygon(fill['path'])))
    for pour in board.pours:
        layer, net = pour['layer'], pour['net']
        bodies, spokes = _copper(pour['pour_fill'])  # arcs, holes and 10 mil units
        for body in bodies.geoms:
            prepare(body)
            islands[net].append(_Metal(layer, body))
        traces[net].extend(_trace(layer, spoke, 10.0, thermal=True) for spoke in spokes.geoms)

    result = []
    for net, pads in sorted(terminals.items()):
        pads.sort(key=lambda item: (item[1]['x_mm'], item[1]['y_mm']))
        if net:
            _route(pads, traces[net], vias[net], islands[net])
        result.extend(row for _, row in pads)
    return result
