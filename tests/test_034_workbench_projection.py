"""Project measured top-side transforms, panel winding, and real probe annuli."""
from copy import deepcopy
from math import cos, sin, radians

import pytest

from wish2care.pcb_projection import _local_dimensions, _path, _bind_targets, pad_point
from wish2care.workbench import _panel
import wish2care.workbench as workbench


@pytest.fixture
def oval():
    return {"layerId": 12, "padAngle": 0, "relativeAngle": 90,
            "defaultPad": {"width": 30, "height": 60, "padType": "OVAL"}}


def test_no_double_rotating_nonzero_component_and_relative_angle(oval):
    part = {"layerId": 1, "angle": 90}
    w, h = _local_dimensions(part, oval)
    assert (w, h) == (.762, 1.524)
    assert (h, w) == (1.524, .762)  # only the outer SVG group rotates
    assert pad_point({"x": 10, "y": 20, "rotation": 90}, {"x": 2, "y": 3}) == (7, 22)
    oval["padAngle"] = 90
    assert _local_dimensions(part, oval) == (1.524, .762)


@pytest.mark.parametrize("key,value", [("layerId", 2), ("relativeAngle", 45),
                                        ("padAngle", 12), ("defaultPad", {"padType": "POLYGON"})])
def test_reject_unmeasured_shapes(oval, key, value):
    oval[key] = value
    with pytest.raises(ValueError):
        _local_dimensions({"layerId": 1, "angle": 0}, oval)


def test_bottom_side_not_inferred(oval):
    with pytest.raises(ValueError):
        _local_dimensions({"layerId": 2, "angle": 0}, oval)


def test_nested_paths_and_hole_scale_once():
    assert _path([["CIRCLE", 100, 200, 62.9921]]) == [["CIRCLE", 2.54, 5.08, 1.6]]
    assert _path([[0, 0, "L", 20, 30, 40, 10, "Z"]]) == [[0, 0, "L", .508, .762, 1.016, .254, "Z"]]
    for invalid in ([[[0, 0, "L", 1, 1]]], [0, 0, "A", 4, 4, 0, 0, 1, 5, 6],
                    [0, 0, "L", 1], ["CIRCLE", 3, 2, -1]):
        with pytest.raises(ValueError):
            _path(invalid)


def test_silk_pad_binding_is_geometric_and_unique():
    pad = {"native_id": "pa", "world_mil": [500, 600], "net": "3V3"}
    pts = [v for a in range(45, 316, 5) for v in
           (round(500 + 55*cos(radians(a)), 1), round(600 + 55*sin(radians(a)), 1))]
    arc = ("ring", pts[:2] + ["L"] + pts[2:])
    result = _bind_targets([{"pads": [pad]}], [arc])
    assert (result[0]["pad_id"], result[0]["net"]) == ("pa", "3V3")
    for copies in ([], [pad, dict(pad, native_id="pb")], [dict(pad, net="")],
                   [dict(pad, world_mil=[510, 600])]):
        with pytest.raises(ValueError):
            _bind_targets([{"pads": copies}], [arc])
    with pytest.raises(ValueError):
        _bind_targets([{"pads": [pad]}], [arc, ("duplicate", arc[1])])
    damaged = deepcopy(arc)
    damaged[1][0] += 3
    with pytest.raises(ValueError):
        _bind_targets([{"pads": [pad]}], [damaged])


def test_panel_preserves_cutouts_and_translation(monkeypatch):
    path = [1, 2, "L", 4, 5, 6, 7, "Z"]
    hole = [1, 2, "A", 3, 3, 0, 0, 1, 7, 2, "Z"]
    shapes = [
        ({"id": "P", "type": "POLY"}, dict(layer=1, name="face", matrix=[1, 0, 0, 0, 1, 0],
                                          ploys=[path, hole], fillColor="#FFF", strokeColor="")),
        ({"id": "T", "type": "STRING"}, dict(layer=1, name="tag", matrix=[1, 0, 70, 0, 1, 90],
                                            value="ACK", fontSize=12, strokeColor="#000")),
    ]
    monkeypatch.setattr(workbench, "effective_records", lambda *_: shapes)
    panel = _panel(None)
    assert panel[0]["cuts"] == [hole] and panel[1]["xy"] == [70, 90]
    assert not panel[0]["legacy"]
    shapes[1][1]["matrix"] = [1, 0, 0, 1, 70, 90]
    with pytest.raises(ValueError, match="mixed"):
        _panel(None)
    shapes[0][1].update(matrix=[1, 0, 0, 1, 0, 0], ploys=[[path]])
    assert _panel(None)[0]["legacy"]
    shapes[0][1]["matrix"] = [1, 0, 0, 0, 1, 0]
    with pytest.raises(ValueError, match="invalid panel contours"):
        _panel(None)
