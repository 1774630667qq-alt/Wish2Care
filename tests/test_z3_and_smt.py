import pytest
from wish2care.z3_architect import solve_architecture, solve_family_architecture
from wish2care.families.care_mesh_pro import build_care_mesh_pro
from wish2care.smt_optimizer import optimize_smt_boards

def test_default_pin_solution_is_sat():
    assert solve_architecture()["status"] == "sat"

@pytest.mark.parametrize("name", ["BUZZER_PWM", "NIGHT_LIGHT_PWM", "VIB_DRIVE", "I2C_SDA", "RS485_TX"])
def test_outputs_never_use_input_only_gpios(name):
    result = solve_architecture({"analog_channels": [], "digital_channels": [name]})
    assert result["assignments"][name] not in {34, 35, 36, 39}

def test_overload_returns_real_core():
    result = solve_architecture({"analog_channels": [], "digital_channels": ["BUZZER_PWM"]}, gpio_count=1)
    assert result["status"] == "unsat" and result["unsat_core"]

def test_family_solver_returns_each_board():
    assert set(solve_family_architecture()) == {"CareCore-Hub", "CareSentinel-Wet", "CarePager-Mate"}

def test_smt_optimizer_reports_basic_ratio():
    boards = [{"components": [item.__dict__ for item in board.components]} for board in build_care_mesh_pro().boards]
    report = optimize_smt_boards(boards)
    assert report["basic_part_ratio"] >= 0.77 and report["unique_extended_count"] == 11
    assert {"C146125", "C146126", "C146127"}.issubset(report["extended_parts"])
    assert report["extended_parts"].count("C146125") == 1

def test_32u_package_body_uses_external_antenna_module_dimensions():
    from wish2care.catalog import package_body_mm
    assert package_body_mm("C328062", "Module-38P") == (18.0, 19.2)

def test_xh_connectors_keep_lceda_extended_classification():
    from wish2care.catalog import CATALOG
    for part, lcsc_id in (("conn_xh_2p", "C146125"), ("conn_xh_3p", "C146126"), ("conn_xh_4p", "C146127")):
        entry = CATALOG[part]
        assert entry["lcsc_id"] == lcsc_id
        assert entry["library_class"] == entry["jlcpcb_class"] == "Extended Part"
