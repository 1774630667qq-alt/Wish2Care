import json
from pathlib import Path

from wish2care.families.care_mesh_pro import build_care_mesh_pro
from wish2care.ir import validate_ir
from wish2care.audit.sbh_fixtures import family_board_dict
from wish2care.smt_optimizer import optimize_smt_boards
from wish2care.spice_verifier import verify_ups_transient


def _pin_assignments(board):
    return {pin for net in board.nets for pin in net.pins}


def test_zero_floating_family_components():
    family = build_care_mesh_pro()
    assert validate_ir(family) == []
    for board in family.boards:
        assigned = _pin_assignments(board)
        assert all(any(pin.startswith(item.ref + ".") for pin in assigned) for item in board.components)


def test_two_terminal_parts_have_two_distinct_nets():
    family = build_care_mesh_pro()
    for board in family.boards:
        by_pin = {pin: net.name for net in board.nets for pin in net.pins}
        for item in board.components:
            roles = __import__("wish2care.catalog", fromlist=["CATALOG"]).CATALOG[item.catalog_id]["pin_roles"]
            if len(roles) == 2:
                assert len({by_pin[f"{item.ref}.{pin}"] for pin in roles}) == 2


def test_each_3v3_board_has_real_ldo():
    for board in build_care_mesh_pro().boards:
        ldos = [item for item in board.components if item.catalog_id.startswith("ldo_")]
        assert ldos
        assert any(net.name == "3V3" and any(pin.startswith(ldo.ref + ".5") for pin in net.pins)
                   for ldo in ldos for net in board.nets)


def test_ups_zero_power_causal_counterfactual():
    result = verify_ups_transient(output_dir="D:/Wish2Care_Toolchains/tmp/tests-028")
    assert result["ok"]
    assert 3.15 <= result["v3v3_min_v"] <= result["v3v3_max_v"] <= 3.35
    assert result["zero_power_v3v3_max_v"] < 0.05


def test_smt_objective_is_real_z3_cost():
    boards = [family_board_dict(board) for board in build_care_mesh_pro().boards]
    result = optimize_smt_boards(boards)
    assert result["solver"] == "z3.Optimize"
    assert result["objective_cents"] > 0
    assert result["objective"] == result["objective_cents"] / 100
