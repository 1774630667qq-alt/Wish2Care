"""Regression of the deterministic DRC-independent silk proposal."""
from __future__ import annotations

import pytest

from eda_adapter.industrial_silkscreen import (
    Board, Mark, PROBES, check_row, choose, dimensions, targets,
)


def board_data():
    return dict(
        number=2, width=1200, height=900, rf=[800, 780, 1080, 880],
        bodies={"R6": [479, 381, 521, 479]}, refs={"R6": {}},
        vias={"v": [590, 430, 614, 454]}, holes={"h": [100, 100, 225, 225]},
        fptext={"logo": [700, 300, 750, 360]},
        pads={
            "native-1": dict(ref="R6", pin="1", center=(500, 400), net="3V3",
                             bounds=[483, 384, 517, 416]),
            "native-2": dict(ref="R6", pin="2", center=(500, 460), net="OTHER",
                             bounds=[483, 444, 517, 476]),
        },
        targets=[("TP_WET_3V3", "3V3", 29.21, 4.9454)],
    )


def test_font_units_match_calibrated_text_and_rotations():
    assert dimensions("R17", 35, 0) == (52.5, 35)
    assert dimensions("R17", 35, 90) == (35, 52.5)
    assert dimensions("CareMesh Pro · CareCore-Hub V2.0", 55, 0) == (907.5, 55)
    assert dimensions("Wish2Care Open Hardware · SELV <=5V", 32, 0) == (576, 32)
    for invalid in ["", "\tACK", "a\nb"]:
        with pytest.raises(ValueError):
            dimensions(invalid, 32, 0)
    with pytest.raises(ValueError):
        dimensions("R6", 32, 35)


def test_reference_placement_avoids_real_bodies_and_holes():
    board = Board(board_data())
    proposals = board.references()["R6"]
    assert proposals and all(board.free(q.ink) for q in proposals)
    assert {q.side for q in proposals} >= {"north", "south", "west"}
    for box in ((1, 1, 30, 30), (720, 300, 761, 325), (592, 432, 596, 449),
                (485, 392, 488, 408), (205, 115, 255, 150), (790, 790, 890, 880)):
        assert not board.free(box)
    data = board_data()
    data["bodies"]["R6"][2] = float("nan")
    with pytest.raises(ValueError):
        Board(data)


def test_five_markers_are_existing_lands_not_electrical_connections():
    assert sum(map(len, PROBES.values())) == 5
    proposal = targets(Board(board_data()))["TP_WET_3V3"]
    assert (proposal["pad_id"], proposal["pin"], proposal["net"]) == ("native-1", "1", "3V3")
    assert proposal["center_mm"] == pytest.approx([12.7, 10.16])
    assert proposal["center_mm"] != proposal["legacy_mm"]
    assert proposal["layer"] == 3 and proposal["line_width"] == 5
    assert proposal["start_deg"] == 135 and proposal["end_deg"] == 405
    assert proposal["points"][0] != proposal["points"][-1]


@pytest.mark.parametrize("change", ["no_pin", "ambiguous", "wrong_net", "stale", "via", "inside", "wrong_side"])
def test_target_identity_and_copper_blockers_fail_closed(change):
    data = board_data()
    if change == "no_pin":
        del data["pads"]["native-1"]
    if change == "ambiguous":
        data["pads"]["copy"] = data["pads"]["native-1"].copy()
    if change == "wrong_net":
        data["pads"]["native-1"]["net"] = "BAT"
    if change == "stale":
        data["targets"][0] = ("TP_WET_3V3", "BAT", 1, 2)
    if change == "via":
        data["vias"]["v"] = [438, 390, 454, 410]
    if change == "inside":
        data["pads"]["native-2"]["center"] = (554, 400)
    if change == "wrong_side":
        # This orientation was rejected by the first positive fixture. Keep it
        # as a negative rather than relaxing the open arc around the real R6.
        data["bodies"]["R6"] = [479, 382, 581, 418]
        data["pads"]["native-2"].update(center=(560, 400), bounds=[543, 384, 577, 416])
    with pytest.raises(ValueError):
        targets(Board(data))


def test_rotated_header_is_not_printed_in_reverse_order():
    b = Board(board_data())
    b.raw["pads"] = {
        "p1": {"ref": "J3", "pin": "1", "net": "VIN", "center": [100, 100]},
        "p2": {"ref": "J3", "pin": "2", "net": "GND", "center": [100, 200]},
    }
    check_row(b, "J3", 90, ("VIN", "GND"))
    with pytest.raises(ValueError):
        check_row(b, "J3", 270, ("VIN", "GND"))
    with pytest.raises(ValueError):
        check_row(b, "J3", 90, ("GND", "VIN"))


def test_backtracking_never_chooses_overlapping_ink():
    def m(k, x):
        return Mark(k, k, x, 100, 0, 35, 6, "west", 0)

    decision = choose({"A": [m("A", 100), m("A", 160)], "B": [m("B", 100)]})
    assert decision["A"].x == 160
    with pytest.raises(ValueError, match="complete assignment"):
        choose({"A": [m("A", 100)], "B": [m("B", 102)]})
    with pytest.raises(ValueError, match="search exhausted"):
        choose({"A": [m("A", 100)]}, visit_limit=0)
