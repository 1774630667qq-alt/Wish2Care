"""Silk geometry is checked independently of the candidate search."""
from itertools import combinations
from math import hypot

import pytest

from eda_adapter.v3.silk import plan_silk


def _plan(width, height, boxes, *, holes=(), keepouts=()):
    layout = dict(width=width, height=height, courtyards=boxes, holes=holes,
                  hole_keepout_radius=197, keepouts=keepouts)
    parts = {ref: {'ref': ref} for ref in boxes}
    labels = plan_silk(parts, layout)
    assert labels.keys() == parts.keys()
    ink = {}
    for ref, mark in labels.items():
        x, y, size, angle = (mark[k] for k in ('x', 'y', 'size', 'angle'))
        assert size in (32, 36) and angle in (0, 90)
        # Half-width ASCII in the calibrated font plus a 6 mil stroke.
        dx, dy = len(ref) * size / 4 + 3, size / 2 + 3
        if angle:
            dx, dy = dy, dx
        assert 12 + dx <= x <= width - 12 - dx
        assert 12 + dy <= y <= height - 12 - dy
        for a, b, c, d in (*boxes.values(), *keepouts):
            assert max(a - x - dx, b - y - dy, x - dx - c, y - dy - d) >= 6
        for a, b in holes:
            assert hypot(max(abs(x - a) - dx, 0), max(abs(y - b) - dy, 0)) >= 197
        ink[ref] = (x - dx, y - dy, x + dx, y + dy)
    for (a, b, c, d), (e, f, g, h) in combinations(ink.values(), 2):
        assert max(a - g, b - h, e - c, f - d) >= 6
    return labels


def test_adjacent_references_share_a_narrow_corridor_without_crossing():
    boxes = {'R11': (22, 15, 56, 70), 'R12': (65, 15, 99, 70), 'R13': (108, 15, 142, 70)}
    labels = _plan(215, 132, boxes)
    assert labels == _plan(215, 132, dict(reversed(boxes.items())))
    assert labels['R11']['x'] < labels['R12']['x'] < labels['R13']['x']


def test_only_a_small_rotated_reference_fits_beside_the_rf_exclusion():
    labels = _plan(186, 100, {'SW1': (12, 10, 84.52, 90)}, keepouts=[(136, 0, 186, 100)])
    assert labels['SW1']['angle'] == 90
    assert labels['SW1']['size'] == 32


def test_mounted_connector_uses_clear_corner_outside_the_circular_keepout():
    # The only open corner is inside the bounding square of the hole.
    labels = _plan(270, 270, {'J1': (0, 254, 210, 263)}, holes=[(55, 55)])
    assert labels['J1']['x'] > 201 and labels['J1']['y'] > 201


def test_large_package_designator_stays_centered_by_its_own_courtyard():
    label = _plan(2000, 1200, {'U1': (400, 300, 1100, 900)})['U1']
    assert label['x'] == 750
    assert min(abs(label['y'] - 300), abs(label['y'] - 900)) < 35


def test_no_partial_plan_when_even_one_reference_cannot_fit():
    with pytest.raises(ValueError, match='no available placement|no complete assignment'):
        _plan(140, 90, {'C1': (0, 0, 39, 90), 'R1': (100, 0, 140, 90)})
