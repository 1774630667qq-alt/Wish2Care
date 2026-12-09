import pytest
from eda_adapter.pcb_placer import anneal_place, place_components
from wish2care.families.care_mesh_pro import build_care_mesh_pro

def _parts():
    return [{"ref": f"R{i}", "x_mm": 0, "y_mm": 0, "courtyard": [(-1,-1),(1,-1),(1,1),(-1,1)], "nets": ["BUS"]} for i in range(5)]

def test_grid_placement_fits_board():
    assert len(place_components(_parts(), width_mm=30, height_mm=10)) == 5

def test_annealing_report_is_deterministic():
    one = anneal_place(_parts(), 30, 10, return_report=True)
    two = anneal_place(_parts(), 30, 10, return_report=True)
    assert one["hpwl_after"] == two["hpwl_after"] and not one["courtyard_intersections"]

@pytest.mark.parametrize("board", build_care_mesh_pro().boards)
def test_board_outlines_are_positive(board):
    assert board.width_mm > 0 and board.height_mm > 0 and len(board.keepouts) == 1

def test_family_panel_matches_core_dimensions():
    family = build_care_mesh_pro()
    assert family.panel.width_mm == family.boards[0].width_mm and family.panel.height_mm == family.boards[0].height_mm
