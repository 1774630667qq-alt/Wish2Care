from pathlib import Path
import pytest
from wish2care.audit.engine import audit_project
from wish2care.audit.epcb_parser import parse_epcb2
from wish2care.audit.firmware_ast import parse_firmware

PCB = Path("designs/care_node_mini/pcb/PCB1.epcb2")
FW = Path("firmware/care_node_mini")

def test_historical_buzzer_bug_is_detected():
    result = audit_project(PCB, FW)
    assert any(item["code"] == "SBH-001" for item in result["violations"])

def test_historical_parser_has_real_records():
    board = parse_epcb2(PCB)
    assert board["components"] and board["pads"] and board["record_count"] > 100

@pytest.mark.parametrize("rule", [f"SBH-{i:03d}" for i in range(1, 11)])
def test_audit_contract_lists_all_rules(rule):
    assert rule in audit_project(PCB, FW)["rules"]

def test_firmware_ast_contains_source_text():
    parsed = parse_firmware(FW)
    assert parsed["text"] and parsed["sources"]

def test_clean_generated_firmware_has_no_synthetic_bug_keys():
    parsed = parse_firmware("firmware/care_mesh_pro")
    assert "polarity_mismatch" not in parsed and "missing_flyback" not in parsed
