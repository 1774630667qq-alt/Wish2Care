from pathlib import Path
import json

from eda_adapter.sch_multipage import PAGE_ALLOCATION, allocation_manifest, pages, _safe_positions
from eda_adapter.pcb_layout_engine import BOARD_GEOMETRY, board_layout
from eda_adapter.panel_synthesizer import build_panel_records
from eda_adapter.freerouting_pipeline import dsn_rule_block
from wish2care.workbench import _parse_epcb2


def test_page_count_is_nine(): assert len(pages()) == 9
def test_hub_page_counts(): assert [len(refs) for _, refs in PAGE_ALLOCATION["CareCore-Hub"]] == [18, 10, 18, 19]
def test_wet_page_counts(): assert [len(refs) for _, refs in PAGE_ALLOCATION["CareSentinel-Wet"]] == [16, 13]
def test_pager_page_counts(): assert [len(refs) for _, refs in PAGE_ALLOCATION["CarePager-Mate"]] == [17, 8, 19]
def test_total_component_allocation(): assert sum(len(refs) for entries in PAGE_ALLOCATION.values() for _, refs in entries) == 138
def test_no_schematic_page_is_empty(): assert all(len(page.refs) >= 8 for page in pages())
def test_page_positions_stay_above_title_block(): assert all(y >= 300 for page in pages() for x, y in _safe_positions(page.refs).values())
def test_board_dimensions_are_locked(): assert [(v["width_mm"], v["height_mm"]) for v in BOARD_GEOMETRY.values()] == [(85.0, 60.0), (55.0, 42.0), (60.0, 55.0)]
def test_rf_keepouts_have_four_coordinates(): assert all(len(v["rf_keepout"]) == 4 for v in BOARD_GEOMETRY.values())
def test_board_spacing_is_six_mil(): assert all(board_layout(k)["safe_spacing_mil"] == 6.0 for k in BOARD_GEOMETRY)
def test_board_margin_is_eight_tenths(): assert all(board_layout(k)["edge_margin_mm"] == 0.8 for k in BOARD_GEOMETRY)
def test_dsn_compensation_rule(): assert "6.6" in dsn_rule_block() and "5.0" in dsn_rule_block()
def test_panel_uses_ploys(): assert all('"ploys"' in line for line in build_panel_records() if '"type":"POLY"' in line)
def test_panel_layers_cover_all_required_layers():
    layers = {json.loads(line.split("||", 1)[1][:-1]).get("layer") for line in build_panel_records() if '"type":"POLY"' in line or '"type":"STRING"' in line}
    assert {1, 2, 3, 4, 7}.issubset(layers)
def test_panel_has_more_than_twenty_five_primitives(): assert sum('"type":"POLY"' in x or '"type":"STRING"' in x for x in build_panel_records()) >= 25
def test_panel_is_lf_terminated(): assert all("\r" not in x for x in build_panel_records())
def test_panel_has_ack_and_safe_labels():
    text = "\n".join(build_panel_records()); assert "一键消警" in text and "守护正常 SAFE" in text
def test_epcb_parser_reads_real_lines():
    parsed = _parse_epcb2(Path("designs/staging/care_mesh_pro_v2/pcb/PCB1.epcb2")); assert len(parsed["lines"]) > 100 and len(parsed["vias"]) > 10
def test_epcb_parser_reads_copper_fills():
    parsed = _parse_epcb2(Path("designs/staging/care_mesh_pro_v2/pcb/PCB1.epcb2")); assert any(x["net"] == "GND" for x in parsed["fills"])
def test_workbench_has_v4_artifact(tmp_path, pytest_reuse):
    result = pytest_reuse.build_workbench(tmp_path / "workbench.html"); text = (tmp_path / "workbench.html").read_text(encoding="utf-8"); assert result["artifact_schema"].endswith("/v4") and "CareMesh Pro Engineering Workbench v4" in text

def test_workbench_is_offline(tmp_path, pytest_reuse):
    pytest_reuse.build_workbench(tmp_path / "workbench.html"); text = (tmp_path / "workbench.html").read_text(encoding="utf-8"); assert "fetch(" not in text and "https://" not in text

def test_workbench_includes_real_waveform_names(tmp_path, pytest_reuse):
    pytest_reuse.build_workbench(tmp_path / "workbench.html"); text = (tmp_path / "workbench.html").read_text(encoding="utf-8"); assert "ups_transient" in text and "ct_bode" in text and "eolr_staircase" in text
