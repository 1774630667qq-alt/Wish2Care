"""Exercise the G05 corpus and physical SPECCTRA input without an editor or router process."""
from collections import Counter
import json
from math import pi
from pathlib import Path

import pytest
from shapely import Point

from eda_adapter.v3.dynamic_freerouting import _prepare
from eda_adapter.v3.netlist import board_parts
from eda_adapter.v3.routability import offline_dsn, variants, verify_benchmark
from wish2care.v3.synthesizer import synthesize_family


def test_benchmark_covers_distinct_fitted_combinations():
    cases = list(variants())
    combinations = {tuple(sorted(p['sku'] for p in parts.values())) for _, parts in cases}
    assert len(combinations) == len(cases) >= 20
    assert {'T1', 'T2', 'T4'} <= {case['topology'] for case, _ in cases}
    assert {'kitchen', 'bathroom', 'bedside'} <= {case['board_id'] for case, _ in cases}
    assert len({case['connectors'] for case, _ in cases}) >= 3
    assert {'C255316', 'C255327', 'C82227', 'C77361', 'C128989', 'C146128'} <= {
        sku for skus in combinations for sku in skus}


def test_rotated_usb_shell_npth_and_passive_nc_copper():
    # Isolate these two real footprints at orthogonal rotations so board packing
    # cannot mask a local/absolute coordinate error in the exporter.
    parts = board_parts(synthesize_family('厨房漏水、无源蜂鸣器'), 'kitchen')
    usb, = (p['ref'] for p in parts.values() if p['sku'] == 'C167321')
    buzzer, = (p['ref'] for p in parts.values() if p['sku'] == 'C255316')
    selected = {ref: parts[ref] for ref in (usb, buzzer)}
    layout = {'width': 1400, 'height': 900, 'holes': [], 'keepouts': [], 'placements': {
        usb: {'x': 400, 'y': 400, 'angle': 90}, buzzer: {'x': 1000, 'y': 400, 'angle': 270}}}
    counts = {}
    _, _, _, copper, boundary = _prepare(offline_dsn(selected, layout), layout, counts)
    assert boundary.bounds == (0, 0, 1400, 900)
    assert counts['pins'] == 20 and counts['connected'] == 12
    slots = [c for c in copper if c.kind == 'pad' and c.net == 'GND' and c.geometry.area > 2000]
    assert len({c.identity for c in slots}) == 4
    assert Counter(c.layer for c in slots) == {'TopLayer': 4, 'BottomLayer': 4}
    first = next(c for c in slots if c.geometry.contains(Point(503.7, 229.9)))
    assert first.geometry.area == pytest.approx(47.2 * (70.9-47.2) + pi * 23.6**2, rel=0.0011)
    holes = [c for c in copper if c.kind == 'slot' and c.radius == 14.8]
    assert Counter(c.layer for c in holes) == {'TopLayer': 2, 'BottomLayer': 2}
    assert {tuple(c.geometry.coords[0]) for c in holes} == {(362.4, 286.2), (362.4, 513.8)}
    # Pad 4 has a bevel, and is NC but still obstructs the router.
    clipped, = (c for c in copper if c.kind == 'pad' and c.geometry.contains(Point(1151.575, 248.425)))
    assert not clipped.net and not clipped.geometry.covers(Point(1185, 215))
    assert clipped.geometry.bounds == pytest.approx((1112.205, 209.055, 1190.945, 287.795))
    del selected[usb]['pins']['0']
    with pytest.raises(ValueError, match='pin numbers'):
        offline_dsn(selected, layout)


def test_missing_trials_cannot_be_claimed_as_passing():
    assert not verify_benchmark({'ok': True, 'variants': [], 'total': 20, 'first_rate': 1, 'final_rate': 1})


def test_replay_rejects_forged_solver_and_placement_receipts():
    path = Path(__file__).resolve().parents[1] / 'artifacts/v3/043-m3-native-macro-cad/routability-benchmark.json'
    report = json.loads(path.read_bytes())
    trial = report['variants'][0]['attempts'][-1]
    route = trial['route']
    for record, key, value in ((trial['channels'], 'expansions', 99), (route['sha256s'], 'compensated', '0' * 64),
                               (route['evidence'], 'router_exit', False), (route['evidence'], 'flags', [])):
        original = record[key]
        record[key] = value
        assert not verify_benchmark(report), key
        record[key] = original
