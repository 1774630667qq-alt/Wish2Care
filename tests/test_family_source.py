"""Topology checks compare individual pins, not just aggregate counts."""
from pathlib import Path

import pytest

from wish2care.catalog import CATALOG, package_body_mm
from wish2care.families.care_mesh_pro import build_care_mesh_pro
from wish2care.ir import validate_ir
from wish2care.subcircuits import analog_afe, peripherals_and_bus, power_ups


def test_no_non_0603_package_silently_inherits_an_0603_body():
    for key, part in CATALOG.items():
        if not part.get("lcsc_id"):
            continue
        dims = part["body_width_mm"], part["body_height_mm"]
        assert all(mm > 0 for mm in dims), key
        assert (dims == (1.8, 1.1)) == ("0603" in part["package"]), key
    with pytest.raises(ValueError, match="Unmapped package"):
        package_body_mm("C000", "MISSING-0603-ALIAS")


@pytest.mark.parametrize("part,width,height", [
    ("C146125", 7.5, 5.8), ("C146126", 10.0, 5.8), ("C146127", 12.5, 5.8),
    ("C207022", 2.4, 1.6), ("C82899", 18, 25.5), ("C92489", 2.5, 2.5),
    ("C167321", 9.2, 7.6), ("C255327", 9.6, 9.6),
])
def test_package_aliases_match_envelopes(part, width, height):
    aliases = [p for p in CATALOG.values() if p["lcsc_id"] == part]
    assert aliases
    assert {(p["body_width_mm"], p["body_height_mm"]) for p in aliases} == {(width, height)}


@pytest.mark.parametrize("idx,expected", [(0, 188), (1, 87), (2, 128)])
def test_subcircuits_project_complete_board_graph(idx, expected):
    b = build_care_mesh_pro().boards[idx]
    blocks = [power_ups(board=b.name), peripherals_and_bus(board=b.name)]
    if idx == 0:
        blocks.append(analog_afe())
    components = [part for block in blocks for part in block.components]
    assert sorted(components, key=lambda c: c.ref) == sorted(b.components, key=lambda c: c.ref)
    edges = set()
    for block in blocks:
        assert all(block.constraints[k] for k in ("page_id", "block_id", "block_title"))
        edges.update((p, net.name) for net in block.nets for p in net.pins)
        edges.update((p, net) for net, pins in block.constraints["ports"].items() for p in pins)
    assert edges == {(p, net.name) for net in b.nets for p in net.pins}
    assert len(edges) == expected
    by_ref = {part.ref: part for part in components}
    divider = [(ref, net) for ref, net in edges if net == "BAT_ADC" and ref.startswith("R")]
    assert len(divider) == 2
    assert all(by_ref[pin.split(".")[0]].catalog_id == "res_100k_basic" for pin, _ in divider)


@pytest.mark.parametrize("pin,wrong", [("2", "3V3"), ("3", "GND"), ("6", "3V3")])
def test_sht30_wrong_address_or_strapped_unused_pin_is_rejected(pin, wrong):
    family = build_care_mesh_pro()
    wet = family.boards[1]
    assert not validate_ir(family)
    by_pin = {p: net.name for net in wet.nets for p in net.pins}
    assert by_pin["U3.2"] == "GND"
    assert not {"U3.3", "U3.6"} & by_pin.keys()
    assert CATALOG["temp_hum_sht30"]["i2c_addr"] == "0x44"
    main = Path("firmware/care_mesh_pro/caresentinel_wet/src/main.cpp")
    assert "hal_i2c_xfer(0x44U" in main.read_text(encoding="utf-8")
    for net in wet.nets:
        if f"U3.{pin}" in net.pins:
            net.pins.remove(f"U3.{pin}")
        if net.name == wrong:
            net.pins.append(f"U3.{pin}")
    assert any(f"U3.{pin}: SHT30" in err for err in validate_ir(family))


def test_a_three_pin_ldo_cannot_be_silently_wired_as_a_five_pin_part():
    with pytest.raises(ValueError, match="pin-compatible"):
        power_ups(ldo="ldo_xc6206_3v3")
