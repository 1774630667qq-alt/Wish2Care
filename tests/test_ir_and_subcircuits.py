import pytest
from wish2care.catalog import CATALOG
from wish2care.families.care_mesh_pro import build_care_mesh_pro
from wish2care.ir import validate_ir
from wish2care.subcircuits.power_ups import power_ups
from wish2care.subcircuits.analog_afe import analog_afe
from wish2care.subcircuits.peripherals_and_bus import peripherals_and_bus

def test_family_has_three_boards_and_panel():
    family = build_care_mesh_pro()
    assert len(family.boards) == 3 and family.panel.width_mm == 85.0

def test_family_has_real_component_count():
    assert sum(len(board.components) for board in build_care_mesh_pro().boards) >= 80

def test_family_ir_validates_cleanly():
    assert validate_ir(build_care_mesh_pro()) == []

@pytest.mark.parametrize("builder", [power_ups, analog_afe, peripherals_and_bus])
def test_subcircuit_builders_are_pin_level(builder):
    result = builder()
    assert result.components and result.nets
    assert all(len(net.pins) >= 2 and all("." in pin for pin in net.pins) for net in result.nets)

@pytest.mark.parametrize("part", ["diode_ss14", "pmos_ao3401a", "charger_tp4056", "ldo_me6211_3v3", "opamp_mcp6002", "rs485_sp3485", "temp_hum_hdc1080", "env_bme280"])
def test_catalog_pin_roles_are_present(part):
    assert CATALOG[part]["pin_roles"]

def test_family_basic_part_ratio():
    family = build_care_mesh_pro()
    parts = [item for board in family.boards for item in board.components]
    basic = sum(CATALOG[item.catalog_id].get("jlcpcb_class", CATALOG[item.catalog_id].get("library_class")) == "Basic Part" for item in parts)
    assert basic == 109 and basic / len(parts) >= 0.77
