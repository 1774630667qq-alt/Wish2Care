from pathlib import Path
import pytest
from eda_adapter.freerouting_pipeline import patch_dsn
from wish2care.harness_verifier import check_connectors
from wish2care.audit.epcb_parser import parse_epcb2
from wish2care.pcb_projection import project_pcb
from tools.eda_boundary.native_records import spacing_mil

PCB = Path("designs/staging/care_mesh_pro_v2/pcb")
BOARDS = ["CareCore-Hub", "CareSentinel-Wet", "CarePager-Mate"]
DSN = """(PCB test (resolution mil 1000)
(structure (boundary(path signal 0 0 1 1 0)) (rule(clear 4.05)) (rule(width 10.05))
(layer TopLayer (type signal)) (layer BottomLayer (type signal)))
(placement (component fp (place R1 123 456 front 0)))
(library (image fp (pin p 1 0 0)))
(network (net VBAT (pins R1-1)) (net "ADC" (pins R1-2))
(class a VBAT (circuit (use_via via0)) (rule (width 10) (clearance 4)))
(class b "ADC" (circuit (use_via via0)) (rule (width 10) (clearance 4)))))"""


def test_patch_rules_without_rewriting_footprints():
    result = patch_dsn(DSN)
    assert "(place R1 123 456 front 0)" in result and "R1-1" in result
    assert "(clear 5.0 (type smd_smd))" in result
    assert "(clear 6.6 (type default_smd))" in result
    assert result.count("(width 20.0)") == 1 and result.count("(clearance 6.6)") == 2
    assert "(clearance 4)" not in result and "(clear 4.05)" not in result


@pytest.mark.parametrize("bad", ["(pcb CareMesh (parser Eagle 6.6) (rule(clear 6.6)))",
                                 DSN.replace("mil", "mm"), DSN[:-1], DSN.replace("class a VBAT", "class a GND")])
def test_unsupported_dsn_does_not_claim_routing(bad):
    with pytest.raises(ValueError):
        patch_dsn(bad)


@pytest.mark.parametrize("board,port,link", [(0, "J4", 0), (2, "J4", 0), (1, "J3", 1), (0, "J6", 2)])
def test_pin_swap_detected_even_when_all_nets_exist(board, port, link):
    boards = {key: parse_epcb2(PCB / f"PCB{i}.epcb2") for i, key in enumerate(BOARDS, 1)}
    c = next(part for part in boards[BOARDS[board]]["components"] if part["ref"] == port)
    pins = c["pin_nets"]
    pins["1"], pins["2"] = pins["2"], pins["1"]
    assert not check_connectors(boards)[link]["ok"]


@pytest.mark.parametrize("index,outline,threshold", [(1, [85, 60], 3.5433),
                                                       (2, [55, 42], 3.5433), (3, [55, 42], 4.0)])
def test_native_geometry_does_not_use_intent_as_measurement(index, outline, threshold, r2_capture):
    stage, _ = r2_capture
    # Baseline regression: if the board changes, review these observed anomalies.
    pcb = project_pcb(stage / "pcb" / f"PCB{index}.epcb2")
    x, y = [v for v in pcb["outlines"][0] if isinstance(v, float)][4:6]
    assert [round(x), round(y)] == outline
    assert pcb["min_spacing_mil"] == pytest.approx(threshold, abs=0.0001)
    assert all(max(n for n in polygon if isinstance(n, float)) < 3 for polygon in pcb["declared_rf"])
    assert sum(len(part["pads"]) for part in pcb["components"]) == [229, 122, 164][index - 1]


def test_malformed_rule_matrix_is_not_empty_pass():
    with pytest.raises(ValueError):
        spacing_mil([({"type": "RULE"}, {"ruleContext": {"safeSpacing": [{"content": [["4.0"]]}]}})])


def test_rf_intent_matches_independent_layout_contract():
    from eda_adapter.pcb_layout_engine import BOARD_GEOMETRY
    from wish2care.families.care_mesh_pro import build_care_mesh_pro
    for i, board in enumerate(build_care_mesh_pro().boards, 1):
        x0, y0, x1, y1 = BOARD_GEOMETRY[f"PCB{i}"]["rf_keepout"]
        assert board.keepouts[0].polygon == [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
