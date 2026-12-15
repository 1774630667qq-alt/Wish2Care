"""Electrical values come from the fitted DEVICE, including after replacements."""
import json

import pytest

from wish2care.v3.mutations import STAGE
from wish2care.v3.native import _documents, board_from_documents
from wish2care.v3.physical_faults import mutated_board
from wish2care.v3.physical_parts import resolve_parts, verify_elib


HUB = STAGE / "pcb/PCB1.epcb2"


def test_r6_inventory_and_native_si_values():
    actual = {}
    for number in (1, 2, 3):
        path = STAGE / f"pcb/PCB{number}.epcb2"
        docs = _documents(path)
        board = board_from_documents(docs)
        parts = resolve_parts(docs, board)
        assert parts.keys() == board.components.keys()
        for ref, part in parts.items():
            assert part["pin_nets"] == board.components[ref]["pin_nets"]
            attrs = part["source"]["attributes"]
            assert attrs["Supplier Part"] == part["lcsc_id"]
            assert attrs["Manufacturer Part"] == part["device_name"]
            model = part["kind"], part["value_si"]
            assert actual.setdefault(part["lcsc_id"], model) == model
        json.dumps(parts, allow_nan=False)
    assert {sku: v for sku, (k, v) in actual.items() if k == "R"} == {
        "C22775": 100, "C22787": 120, "C23138": 330, "C21190": 1000, "C4190": 2200,
        "C22978": 3300, "C23162": 4700, "C23186": 5100, "C25804": 10000, "C22809": 15000,
        "C31850": 22000, "C25803": 100000,
    }
    assert {sku: v for sku, (k, v) in actual.items() if k == "C"} == {"C14663": 100e-9, "C45783": 22e-6}
    assert actual["C255327"] == ("BUZZER", 2700)
    for sku, kind in {"C15127": "PMOS", "C20917": "NMOS", "C2480": "SS14", "C82942": "LDO",
                      "C7377": "OPAMP", "C207022": "FUSE", "C77361": "SENSOR", "C2290": "LED"}.items():
        assert actual[sku] == (kind, None)


def test_replacement_changes_one_instance_even_after_renaming():
    with mutated_board(HUB, fault="R22=C25804", rename=True) as path:
        docs = _documents(path)
        parts = resolve_parts(docs, board_from_documents(docs))
    for ref, sku, value, ohms in (("R220", "C25804", "10kΩ", 10000), ("R170", "C31850", "22kΩ", 22000)):
        part = parts[ref]
        assert (part["lcsc_id"], part["value_si"]) == (sku, ohms)
        assert part["source"]["attributes"]["Value"] == value
    assert parts["R220"]["device_uuid"] != parts["R170"]["device_uuid"]


@pytest.mark.parametrize("field, replacement", [
    ('"Value":"22kΩ"', '"Value":"10kΩ"'),
    ('"Value":"22kΩ"', '"Value":null'),
    ('"Value":"22uF"', '"Value":"22nF"'),
    ('"Manufacturer Part":"AO3401A"', '"Manufacturer Part":"AO3400A"'),
    ('"Dropout Voltage":"260mV@(200mA)"', '"Dropout Voltage":"unknown"'),
])
def test_conflicting_or_unusable_device_metadata_is_blocked(field, replacement):
    with mutated_board(HUB) as path:
        data = path.read_bytes()
        path.write_bytes(data.replace(field.encode(), replacement.encode(), 1))
        docs = _documents(path)
        board = board_from_documents(docs)
        with pytest.raises(ValueError):
            resolve_parts(docs, board)


def test_missing_library_fails_without_creating_it(tmp_path):
    db = tmp_path / "missing.elib"
    docs = _documents(HUB)
    parts = resolve_parts(docs, board_from_documents(docs))
    report = verify_elib({"PCB1:R22": parts["R22"]}, db)
    assert not report["ok"] and report["error"] and not db.exists()
