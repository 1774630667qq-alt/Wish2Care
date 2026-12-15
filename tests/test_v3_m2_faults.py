"""Fault controls operate on saved native boards, before physics extraction."""
from dataclasses import replace
import os

import pytest

from wish2care.toolchain import toolchain_root
from wish2care.v3.mutations import STAGE
from wish2care.v3.native import parse_native_epcb2
from wish2care.v3.physical_faults import mutated_board

HUB = STAGE / "pcb/PCB1.epcb2"


def test_misstuff_rebinds_only_the_selected_instance_and_cleans_up():
    original = parse_native_epcb2(HUB)
    with mutated_board(HUB, fault="R22=C25804") as path:
        assert path.name == HUB.name
        tmp = toolchain_root(ci=os.environ.get("CI") == "true") / "tmp"
        assert path.parent.parent.resolve() == tmp.resolve()
        actual = parse_native_epcb2(path)
    assert not path.parent.exists()
    assert parse_native_epcb2(HUB) == original
    expected = original.components.copy()
    donor = expected["R21"]
    assert donor["lcsc_id"] == "C25804" and donor["value"] == "10kΩ"
    assert expected["R22"]["lcsc_id"] == expected["R24"]["lcsc_id"] == "C31850"
    expected["R22"] = dict(expected["R22"], **{key: donor[key] for key in
                            ("lcsc_id", "catalog_id", "device_uuid", "device_name", "value")})
    assert actual == replace(original, components=expected)


def test_unknown_device_reaches_native_catalog_lookup_and_cleans_up_on_error():
    with pytest.raises(KeyError) as error:
        with mutated_board(HUB, fault="R22=C999999999") as path:
            parse_native_epcb2(path)
    assert error.value.args == ("C999999999",)
    assert not path.parent.exists()


@pytest.mark.parametrize("number", [1, 2, 3])
def test_renaming_preserves_all_electrical_and_connector_data(number):
    source = STAGE / "pcb" / f"PCB{number}.epcb2"
    original = parse_native_epcb2(source)
    with mutated_board(source, rename=True) as path:
        actual = parse_native_epcb2(path)
    refs = {p["id"]: ref for ref, p in actual.components.items()}
    expected = {}
    for ref, part in original.components.items():
        new = refs[part["id"]]
        assert (new == ref) == (ref in original.connectors)
        expected[new] = dict(part, ref=new)
    if number == 1:
        for ref in ("R22", "R21", "U4"):
            assert refs[original.components[ref]["id"]] == ref + "0"
    pads = {i: dict(pad, ref=refs[pad["component_id"]]) for i, pad in original.pad_net_records.items()}
    assert actual == replace(original, components=expected, pad_net_records=pads)


def test_cut_leaves_the_vbus_divider_intact_and_opens_only_the_mcu_pad():
    original = parse_native_epcb2(HUB)
    with mutated_board(HUB, cut=True) as path:
        actual = parse_native_epcb2(path)
    mcu = original.components["U3"]
    assert mcu["pin_nets"]["9"] == "VBUS_SENSE_ADC"
    pad_id, = (i for i, pad in original.pad_net_records.items() if pad["ref"] == "U3" and pad["pin"] == "9")
    mcu["pin_nets"]["9"] = ""
    original.pad_net_records[pad_id]["net"] = ""
    assert actual == original


@pytest.mark.parametrize("fault", ["../R22=C25804", "R22=C25804/../x", "R22=C25804\n", "R999=C25804", "R22=C45783"])
def test_malformed_absent_or_incompatible_target_is_rejected(fault):
    with pytest.raises(ValueError):
        with mutated_board(HUB, fault=fault):
            pytest.fail("invalid fault yielded a board")
