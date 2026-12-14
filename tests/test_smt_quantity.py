from wish2care.families.care_mesh_pro import build_care_mesh_pro
from wish2care.smt_optimizer import optimize_smt_boards


def test_smt_objective_tracks_real_multiplicity_and_fixed_fees():
    boards = [{"components": [vars(c) for c in board.components]} for board in build_care_mesh_pro().boards]
    report = optimize_smt_boards(boards)
    assert report["role_quantities"]["0:low_side_switch"] == 2
    assert [r for r in report["role_quantities"] if "sensor" in r] == ["1:environment_sensor"]
    assert report["role_quantities"]["1:environment_sensor"] == 1
    assert "C255327" in report["selected_extended_parts"]
    assert report["objective_cents"] == round(100 * report["projected_bom_rmb"]) + 2000 * len(report["selected_extended_parts"])
    assert report["cost"] == 138


def test_multiple_fixed_parts_do_not_multiply_setup():
    board = {"components": [{"catalog_id": "buzzer_2k7_smd"}] * 2}
    report = optimize_smt_boards([board, board])
    assert report["selected_setup_rmb"] == 20
    assert report["estimated_changeover_savings_rmb"] == 20
    assert report["selected_roles"] == {"0": {}, "1": {}}
    assert report["objective"] == 28


def test_empty_board_does_not_buy_three_sensors():
    report = optimize_smt_boards([{}, {}, {}])
    assert report["objective"] == 0 and not report["role_quantities"]


def test_xh_interface_aliases_use_one_changeover_per_supplier_code():
    from wish2care.smt_optimizer import quote_bom

    quote = quote_bom(("conn_xh_2p", "door_contact", "water_leak", "panic_button", "night_light",
                       "conn_xh_3p", "conn_xh_4p", "mmwave_presence"))
    assert quote["basic_count"] == 0
    assert quote["extended_parts"] == ["C146125", "C146126", "C146127"]
    assert quote["setup_rmb"] == 60


def test_actual_pareto_and_smt_quote_share_supplier_class_and_setup():
    from wish2care.pareto import pareto_candidates

    boards = [{"components": [vars(c) for c in b.components]} for b in build_care_mesh_pro().boards]
    report = optimize_smt_boards(boards)
    baseline = next(p for p in pareto_candidates() if p["name"] == "caremesh-me6211-sht30")
    assert baseline["basic_part_ratio"] == report["basic_part_ratio"] == 109 / 138
    assert baseline["unique_extended_parts"] == report["extended_parts"]
    assert report["setup_rmb"] == 220
    assert baseline["cost_rmb"] == report["total_cents"] / 100
