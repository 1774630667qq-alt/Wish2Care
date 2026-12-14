"""Z3 must check the saved circuit, not return a different feasible design."""
import json
from pathlib import Path

import pytest

from wish2care.audit.epcb_parser import parse_epcb2
from wish2care.audit.firmware_ast import parse_firmware
from wish2care.families.care_mesh_pro import build_care_mesh_pro
from wish2care.firmware_gen import FirmwareGenerationError, generate_family
from wish2care.z3_architect import (PCB_GPIO, DEFAULT_FAMILY_REQUIREMENTS, gpio_to_symbol_pin,
                                   solve_family_architecture, solve_architecture)


ROOT = Path("firmware/care_mesh_pro")


@pytest.mark.parametrize("idx,channels", [(1, 17), (2, 10), (3, 13)])
def test_pcb_source_ir_generated_header_agree(idx, channels):
    pcb = parse_epcb2(f"designs/staging/care_mesh_pro_v2/pcb/PCB{idx}.epcb2")
    board = build_care_mesh_pro().boards[idx - 1]
    solved = solve_family_architecture()[board.name]
    module, = [part for part in pcb["components"] if part["lcsc_id"] == "C328062"]
    nets = {pin: n.name for n in board.nets for pin in n.pins}
    target = board.name.lower().replace("-", "_")
    header = parse_firmware(ROOT / target / "src/board_pins.h")
    macros = {role[4:]: v for role, v in header["pin_macros"].items() if role.startswith("PIN_")}
    manifest = json.loads((ROOT / "generation.json").read_text(encoding="utf-8"))
    entry, = [b for b in manifest["boards"] if b["name"] == board.name]
    assert len(macros) == channels
    assert solved["status"] == "sat"
    assert macros == PCB_GPIO[board.name] == solved["assignments"] == entry["pin_map"]
    for role, gpio in macros.items():
        pin = gpio_to_symbol_pin(gpio)
        assert role == module["pin_nets"][pin] == nets[f"{module['ref']}.{pin}"]


def test_repeat_solving_does_not_rewire_boards():
    before = build_care_mesh_pro().to_json()
    solve_architecture()
    assert build_care_mesh_pro().to_json() == before


@pytest.mark.parametrize("role,gpio", [("I2C_SDA", 36), ("DOOR_CONTACT", 17), ("BAT_ADC", 32)])
def test_fixed_pin_still_subject_to_input_wakeup_and_uniqueness_rules(role, gpio):
    requirements = DEFAULT_FAMILY_REQUIREMENTS["CareSentinel-Wet"]
    fixed = dict(requirements["fixed_gpio"], **{role: gpio})
    assert solve_architecture(dict(requirements, fixed_gpio=fixed))["status"] == "unsat"


def test_generation_blocks_mismatched_ir_before_writing(tmp_path):
    family = build_care_mesh_pro()
    for net in family.boards[1].nets:
        if net.name == "I2C_SDA":
            net.pins.remove("U2.27")
    with pytest.raises(FirmwareGenerationError, match="PCB GPIO16"):
        generate_family(family, output=tmp_path)
    assert not list(tmp_path.iterdir())


def test_generation_is_repeatable_and_cannot_delete_foreign_files(tmp_path):
    manifest = generate_family(output=tmp_path)
    assert not (tmp_path / "src").exists()
    notes = [tmp_path / "common/notes.md", tmp_path / "carecore_hub/src/notes.md"]
    for path in notes:
        path.write_text("keep", encoding="utf-8")
    assert generate_family(output=tmp_path) == manifest
    (tmp_path / "src").mkdir()
    custom = tmp_path / "src/main.cpp"
    custom.write_text("keep", encoding="utf-8")
    with pytest.raises(FirmwareGenerationError, match="legacy src"):
        generate_family(output=tmp_path)
    assert all(p.read_text(encoding="utf-8") == "keep" for p in [*notes, custom])
