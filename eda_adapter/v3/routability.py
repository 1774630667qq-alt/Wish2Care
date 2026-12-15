"""G05: solve distinct M1 requests and route their actual two-layer copper offline."""
from __future__ import annotations

from base64 import b64decode, b64encode
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from math import cos, pi, sin
from pathlib import Path
import zlib

from wish2care.toolchain import assert_non_c_drive
from wish2care.v3.benchmarks import BENCHMARK_TEXTS
from wish2care.v3.synthesizer import synthesize_family

from .macro_placer import footprint, place
from .netlist import NATIVE_TEXTS, board_parts, checked_bom
from .route_proof import _attempts, _matches


# Freeze the request set before placement. A failed or congested board stays in
# the denominator. Multiple boards of the same family use the same M1 solution.
_REQUESTS = (
    (NATIVE_TEXTS['T1'], 'bedside'),
    (NATIVE_TEXTS['T2'], 'bathroom', 'bedside'),
    (BENCHMARK_TEXTS['T3'], 'whole_home'),
    (NATIVE_TEXTS['T4'], 'kitchen'),
    ('卫生间漏水', 'bathroom'),
    ('卫生间门磁', 'bathroom'),
    ('卫生间温湿度，电池续航430天', 'bathroom'),
    ('卫生间门磁、毫米波', 'bathroom'),
    ('卫生间温湿度、漏水', 'bathroom'),
    ('卫生间门磁、漏水、毫米波，无线传到床头声光提醒，不要有线总线。', 'bathroom'),
    ('卫生间拉绳监督回路、漏水', 'bathroom'),
    ('床头无源蜂鸣器、一键确认', 'bedside'),
    ('床头声光振动提醒、一键确认', 'bedside'),
    ('床头双路拉绳监督回路、柔光夜灯、无源蜂鸣器', 'bedside'),
    ('床头拉绳、一键确认', 'bedside'),
    ('走廊柔光夜灯、门磁、毫米波', 'hallway'),
    ('入户离家确认', 'entryway'),
    ('厨房漏水、无源蜂鸣器', 'kitchen'),
    ('厨房电器CT监测、一键确认', 'kitchen'),
)
_ATTEMPTS = 3
_LAYERS = ('TopLayer', 'BottomLayer')
_GEOMETRY = ('width', 'height', 'placements', 'holes', 'keepouts')


def _digest(value: dict) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def variants():
    """Yield reproducible board descriptions and fully resolved physical netlists."""
    seen = set()
    for request, *nodes in _REQUESTS:
        ir = synthesize_family(request)
        if ir['status'] != 'sat':
            raise ValueError(f'Infeasible benchmark request {request}: {ir}')
        boards = {board['board_id']: board for board in ir['boards']}
        for node in nodes:
            parts = board_parts(ir, node)
            modules = sorted(f"{m['module']}:{m['variant']}:{m['candidate']}" for m in boards[node]['modules'])
            # Zone, reference designators and GPIO choices cannot create a new topology.
            signature = tuple(sorted((p['module'], p['sku']) for p in parts.values()))
            if signature in seen:
                raise ValueError(f'Duplicate physical module combination in {request}')
            seen.add(signature)
            yield {
                'id': f'{len(seen):02d}-{node}', 'request': request, 'topology': ir['topology'],
                'board_id': node, 'modules': modules, 'parts_sha256': _digest(parts),
                'components': len(parts), 'connectors': sum(
                    p['catalog_id'].startswith(('conn_', 'jack_', 'usb_')) for p in parts.values()),
            }, parts


def _footprints(cases):
    """Match the portable geometry to the installed elib once per distinct SKU."""
    fitted = {p['sku']: p for _, parts in cases for p in parts.values()}
    records = checked_bom(fitted)
    for sku, record in records.items():
        fp = footprint(sku)
        if fp['uuid'] != record['footprint_uuid'] or fp['sha256'] != record['footprint_sha256']:
            raise ValueError(f'{sku}: local library differs from routing geometry')
    return {sku: record['footprint_sha256'] for sku, record in records.items()}


def _rotate(x, y, angle):
    if angle % 90:
        raise ValueError(f'Unsupported non-orthogonal rotation {angle}')
    return ((x, y), (-y, x), (-x, -y), (y, -x))[int(angle % 360 // 90)]


def _coords(*values):
    return ' '.join(f'{n:.6f}'.rstrip('0').rstrip('.') if abs(n) >= 0.0000005 else '0' for n in values)


def _outline(shape, x, y, angle):
    """Closed local padstack polygon in mil, after both footprint and pad rotations."""
    if shape[0] == 'POLY':
        # The elib polygon (e.g. C255316 pin 4) is in footprint coordinates.
        a, b, command, *rest = shape[1]
        if command != 'L' or len(rest) % 2 or rest[-2:] != [a, b]:
            raise ValueError(f'Unsupported pad polygon {shape}')
        points = [(a-x, b-y)] + [(u-x, v-y) for u, v in zip(rest[::2], rest[1::2])]
    elif shape[0] == 'RECT' and not any(shape[3:]):
        w, h = shape[1]/2, shape[2]/2
        points = [(-w, -h), (-w, h), (w, h), (w, -h), (-w, -h)]
    elif shape[0] == 'OVAL':
        # Two semicircles joined by the long sides of the land. With 32 chords
        # per half the largest USB shell pad deviates by less than 0.03 mil.
        w, h = shape[1:]
        if w > h:
            angle += 90
        radius, half = min(w, h)/2, abs(w-h)/2
        arc = [(radius*cos(i*pi/32), half + radius*sin(i*pi/32)) for i in range(33)]
        points = arc + [(-u, -v) for u, v in arc] + [arc[0]]
    else:
        raise ValueError(f'Unsupported copper pad shape {shape}')
    return ' '.join(_coords(*_rotate(u, v, angle)) for u, v in points)


def offline_dsn(parts: dict, layout: dict) -> str:
    """Emit native-style flattened SPECCTRA input. The router adds board guards and rules."""
    if layout['placements'].keys() != parts.keys():
        raise ValueError('Placement and BOM reference sets differ')
    width, height = _coords(layout['width'], layout['height']).split()
    pins, keepouts, stacks = [], [], {}
    nets = defaultdict(list)
    for ref, part in sorted(parts.items()):
        fp = footprint(part['sku'])
        if {pad[0] for pad in fp['pads']} != part['pins'].keys():
            raise ValueError(f'{ref}: footprint and netlist pin numbers differ')
        pos = layout['placements'][ref]
        angle = pos['angle']
        for i, (number, x, y, rotation, hole, shape, layer) in enumerate(fp['pads']):
            # The USB shield has four distinct plated slots numbered 0. Model
            # each terminal on both layers and assign all four to its one net.
            if (layer, bool(hole)) not in ((1, False), (12, True)):
                raise ValueError(f'{ref}: unsupported pad layer or drill')
            pin = f'{ref}_{number}_{i}'
            net = part['pins'][number]
            if net:
                nets[net].append(f'u1-{pin}')
            dx, dy = _rotate(x, y, angle)
            polygon = _outline(shape, x, y, angle + rotation)
            stack = stacks.setdefault((layer, polygon), f'p{len(stacks)}')
            pins.append(f"(pin {stack} {pin} {_coords(pos['x']+dx, pos['y']+dy)})")
        for i, (x, y, radius) in enumerate(fp['npth']):
            dx, dy = _rotate(x, y, angle)
            circle = _coords(2*radius, pos['x']+dx, pos['y']+dy)
            for side in _LAYERS:
                keepouts.append(f'(keepout {ref}_NPTH{i}_{side} (circle {side} {circle}))')
    lines = ['(PCB "Wish2Care"', '(resolution mil 1000)', '(structure',
             f'(boundary (path signal 0 0 0 0 {height} {width} {height} {width} 0 0 0))',
             '(via via0) (grid via 0.1) (grid wire 0.1) (grid place 0.1)',
             '(rule (clear 6.6)) (rule (width 10))',
             '(layer TopLayer (type signal)) (layer BottomLayer (type signal))', *keepouts, ')',
             '(placement (component u1 (place u1 0 0 front 0)))', '(library (image u1', *pins, ')',
             '(padstack via0 (shape (circle TopLayer 24)) (shape (circle BottomLayer 24)))']
    for (layer, polygon), stack in stacks.items():
        shapes = ''.join(f'(shape (polygon {side} 0.1 {polygon}))'
                         for side in (_LAYERS if layer == 12 else _LAYERS[:1]))
        lines.append(f'(padstack {stack} {shapes})')
    lines.append(') (network')
    for net, endpoints in nets.items():
        lines.append(f"(net {net} (pins {' '.join(endpoints)}))")
    for net in nets:
        lines.append(f'(class {net} {net} (circuit (use_via via0)) (rule (width 10) (clearance 6.6)))')
    lines.append(') (wiring))\n')
    return '\n'.join(lines)


def _route(dsn: Path, layout: dict) -> dict:
    from .dynamic_freerouting import route

    result = route(dsn, dsn.parent / 'route', layout)
    proof = {k: result[k] for k in ('ok', 'summary', 'counts', 'sha256s', 'evidence', 'error') if k in result}
    if result['ok']:
        ses = Path(result['ses']).read_bytes()
        if sha256(ses).hexdigest() != result['sha256s']['ses']:
            raise ValueError('Router output digest mismatch')
        # Preserve the actual projected copper for CI without archiving the
        # solver workspace, native executable, absolute paths or logs.
        proof['ses_zlib_base64'] = b64encode(zlib.compress(ses)).decode('ascii')
    return proof


def _plan(parts: dict, attempt: int):
    trial = {'attempt': attempt, 'ok': False}
    try:
        layout = place(parts, attempt=attempt)
    except ValueError as exc:
        # Placement rejects unresolved clearances and exhausted channel expansions.
        # Keep that board in the score and require a fresh placement on the next try.
        trial.update(placed=False, error=str(exc))
        return trial, None
    channels = layout['channels']
    trial.update(placed=layout['ok'], channels={
        'ok': channels['ok'], 'cuts': len(channels['cuts']), 'expansions': channels['expansions'],
        'max_utilization': channels['max_utilization'],
    })
    if not layout['ok'] or not channels['ok'] or channels['max_utilization'] > 0.75:
        return trial, None
    return trial, layout


def _score(rows):
    total = len(rows)
    first = sum(row['attempts'][0]['ok'] for row in rows)
    final = sum(row['attempts'][-1]['ok'] for row in rows)
    return {'total': total, 'first_pass': first, 'final_pass': final,
            'first_rate': first/total, 'final_rate': final/total,
            'ok': total >= 20 and first*100 >= 80*total and final*100 >= 95*total}


def benchmark(out: Path, *, workers: int = 2) -> dict:
    """Run the fixed corpus in a fresh work directory with bounded FreeRouting concurrency."""
    if not 1 <= workers <= 4:
        raise ValueError('Use 1 to 4 concurrent FreeRouting jobs')
    out = assert_non_c_drive(out)
    work = out / 'routing'
    work.mkdir(parents=True, exist_ok=False)
    cases = list(variants())
    footprints = _footprints(cases)
    rows = [dict(info, attempts=[]) for info, _ in cases]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for attempt in range(_ATTEMPTS):
            jobs = []
            # M1 and placement share the default Z3 context. Only the external
            # router and its per-directory postprocessing may run concurrently.
            for row, (_, parts) in zip(rows, cases):
                if attempt and row['attempts'][-1]['ok']:
                    continue
                trial, layout = _plan(parts, attempt)
                row['attempts'].append(trial)
                if layout is None:
                    continue
                geometry = {k: layout[k] for k in _GEOMETRY}
                text = offline_dsn(parts, geometry).encode('ascii')
                path = work / row['id'] / str(attempt) / 'input.dsn'
                path.parent.mkdir(parents=True)
                path.write_bytes(text)
                trial.update(layout=geometry, layout_sha256=_digest(geometry), dsn_sha256=sha256(text).hexdigest())
                jobs.append((trial, pool.submit(_route, path, layout)))
            for trial, job in jobs:
                result = job.result()
                trial.update(route=result, ok=result['ok'])
            if all(row['attempts'][-1]['ok'] for row in rows):
                break
    report = {**_score(rows), 'variants': rows, 'footprints_sha256': footprints}
    payload = json.dumps(report, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')
    if len(payload) > 500_000:
        raise ValueError('Benchmark exceeds the single-file archive size limit')
    (out / 'routability-benchmark.json').write_bytes(payload)
    return report


def _valid_route(result, digest, text, layout):
    from .dynamic_freerouting import audit_session

    _attempts([result], {'attempt': 0})
    hashes = result['sha256s']
    decoder = zlib.decompressobj()
    ses = decoder.decompress(b64decode(result['ses_zlib_base64'], validate=True), 1_000_000)
    if not decoder.eof or decoder.unused_data or sha256(ses).hexdigest() != hashes['ses']:
        return False
    replay = audit_session(text, ses.decode('utf-8'), layout)
    return (replay['ok'] and _matches(result['summary'], replay['summary']) and _matches(result['counts'], replay['counts'])
            and hashes['dsn'] == digest and hashes['compensated'] == replay['compensated'])


def verify_benchmark(report: dict) -> bool:
    """Re-solve requests, regenerate every DSN and audit the recorded solver metrics offline."""
    try:
        rows = report['variants']
        if report['ok'] is not True or len(rows) != sum(len(case)-1 for case in _REQUESTS):
            return False
        cases = list(variants())
        skus = {p['sku'] for _, parts in cases for p in parts.values()}
        if report['footprints_sha256'] != {sku: footprint(sku)['sha256'] for sku in skus}:
            return False
        for row, (info, parts) in zip(rows, cases, strict=True):
            trials = row['attempts']
            if not 1 <= len(trials) <= _ATTEMPTS or any(row[k] != v for k, v in info.items()):
                return False
            for i, trial in enumerate(trials):
                if trial['attempt'] != i or (i and trials[i-1]['ok']):
                    return False
                expected, plan = _plan(parts, i)
                if plan is None:
                    if not _matches(trial, expected):
                        return False
                    continue
                layout = trial['layout']
                if (trial['placed'] is not True or not _matches(trial['channels'], expected['channels'])
                        or not _matches(layout, {key: plan[key] for key in _GEOMETRY})):
                    return False
                text = offline_dsn(parts, layout)
                digest = sha256(text.encode('ascii')).hexdigest()
                result = trial['route']
                if (trial['layout_sha256'] != _digest(layout) or trial['dsn_sha256'] != digest
                        or trial['ok'] is not result['ok'] or type(result['ok']) is not bool
                        or (result['ok'] and not _valid_route(result, digest, text, layout))):
                    return False
            if not trials[-1]['ok'] and len(trials) < _ATTEMPTS:
                return False
        return all(_matches(report[k], v) for k, v in _score(rows).items())
    except (KeyError, ValueError, TypeError, IndexError, AttributeError, zlib.error):
        return False
