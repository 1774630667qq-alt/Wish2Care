"""4.1.126 native device UUIDs are not guessed from component labels."""
import json
from pathlib import Path

import pytest

from wish2care.audit.epcb_parser import parse_epcb2


def fixture(tmp_path, *, inline=None, children=(), descriptor=None, supplier=(), library=True):
    lines = []

    def row(kind, body, key=""):
        header = {"type": kind, "ticket": len(lines) + 1}
        if key:
            header["id"] = key
        payload = "" if body is None else json.dumps(body)
        lines.append(json.dumps(header) + "||" + payload + "|\n")

    if library:
        for ident, number, value in [("d1", "C25804", "10k"), ("d2", "C25803", "100k")]:
            row("DOCHEAD", {"docType": "DEVICE", "uuid": ident})
            row("META", {"attributes": {"Supplier Part": number, "Value": value}}, "META")
    row("DOCHEAD", {"docType": "PCB", "uuid": "board"})
    row("META", {"board": "b"}, "META")
    fields = {"DeviceName": json.dumps(descriptor or {"name": "same display"})}
    if inline:
        fields["Device"] = inline
    row("COMPONENT", {"attrs": fields, "x": 0, "y": 0}, "c")
    row("ATTR", {"parentId": "c", "key": "Designator", "value": "R1"}, "ref")
    for key, target in children:
        row("ATTR", {"parentId": "c", "key": "Device", "value": target} if target else None, key)
    for i, value in enumerate(supplier):
        row("ATTR", {"parentId": "c", "key": "Supplier Part", "value": value}, f"s{i}")
    path = tmp_path / "fixture.epcb2"
    path.write_bytes("".join(lines).encode("utf-8"))
    board = parse_epcb2(path)
    part, = board["components"]
    return board["errors"], part


@pytest.mark.parametrize("attrs", [
    {"inline": "d2"},
    {"children": [("a", "d2")]},
    {"descriptor": {"uuid": "d2", "name": "irrelevant label"}},
    {"inline": "d2", "children": [("a", "d2")], "descriptor": {"uuid": "d2"}},
    {"children": [("a", "d1"), ("a", "d2")]},
    {"children": [("a", "d1"), ("a", None), ("q", "d2")]},
])
def test_inline_child_and_reference_uuid_roundtrip(tmp_path, attrs):
    errors, p = fixture(tmp_path, **attrs)
    assert not errors and p["device_binding"] == "embedded-device"
    assert (p["device_uuid"], p["lcsc_id"], p["value"]) == ("d2", "C25803", "100k")


@pytest.mark.parametrize("attrs,message", [
    ({"inline": "d1", "children": [("a", "d2")]}, "conflicting device"),
    ({"inline": "d2", "descriptor": {"uuid": "d1"}}, "conflicting device"),
    ({"children": [("a", "d2"), ("b", "d1")]}, "conflicting device"),
    ({"children": [("a", "d2")], "supplier": ["C25804"]}, "conflicting supplier"),
    ({"inline": "d2", "supplier": ["C25804", "C25803"]}, "conflicting supplier"),
    ({"descriptor": {"name": "R_C25804", "uuid": "d2"}}, "conflicting supplier"),
    ({"children": [("a", "orphan")]}, "unresolved embedded device"),
    ({"children": [("a", "d1"), ("a", None)]}, "missing embedded device reference"),
    ({}, "missing embedded device reference"),
])
def test_no_last_writer_or_display_name_fallback_on_ambiguity(tmp_path, attrs, message):
    errors, part = fixture(tmp_path, **attrs)
    assert any(message in e for e in errors)
    assert part["lcsc_id"] is None and part["device_binding"] == "unresolved"


def test_library_free_legacy_label_is_not_verified(tmp_path):
    errors, part = fixture(tmp_path, library=False, descriptor={"name": "R_C25803"})
    assert not errors and part["lcsc_id"] == "C25803"
    assert part["device_binding"] != "embedded-device"


@pytest.mark.parametrize("index,count", [(1, 65), (2, 29), (3, 44)])
def test_native_board_references_match_only_embedded_devices(index, count):
    path = Path("designs/staging/care_mesh_pro_v2/pcb") / f"PCB{index}.epcb2"
    board = parse_epcb2(path)
    assert not board["errors"] and len({p["ref"] for p in board["components"]}) == count
    records = {}
    for line in path.read_text("utf-8").splitlines():
        head, body = line.split("||", 1)
        header = json.loads(head)
        if header["type"] == "DOCHEAD":
            active = json.loads(body.removesuffix("|"))
        if header["type"] == "META" and active["docType"] == "DEVICE":
            records[active["uuid"]] = json.loads(body.removesuffix("|"))["attributes"]
    for part in board["components"]:
        assert part["device_binding"] == "embedded-device"
        assert records[part["device_uuid"]]["Supplier Part"] == part["lcsc_id"]
