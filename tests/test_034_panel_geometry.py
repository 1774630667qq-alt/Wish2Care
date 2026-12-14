"""Offline regressions: no editor, service, actual CAD, BOM or hardware needed."""

from copy import deepcopy
import json

import pytest

from eda_adapter.panel_synthesizer import build_panel_records, synthesize
from tools.eda_boundary.native_records import parse_record
from tools.eda_boundary.panel_geometry import review_panel


def _write(path, rows):
    with path.open("xb") as output:
        for h, body in rows:
            output.write((json.dumps(h) + "||" + json.dumps(body, ensure_ascii=False) +
                          "|\n").encode("utf8"))
    return path


def _rows():
    return [parse_record(line) for line in build_panel_records()]


def test_panel_controls_and_print_are_distinct(tmp_path):
    panel = _write(tmp_path / "plate.epan2", _rows())
    proof = review_panel(panel)
    assert proof["layers"] == {1: 22, 2: 2, 3: 1, 4: 11, 7: 1}
    assert proof["element_count"] == 37
    assert not any(proof[k] for k in ("physical_measurement", "native_render_verified",
                                      "for_fabrication", "center_comparison"))
    assert proof["circles_mm"]["ACK_BUN"] == pytest.approx([43, 30, 14], abs=0.00055)
    assert proof["circles_mm"]["ACK_GUIDE_RING"] == pytest.approx([43, 30, 20], abs=0.00055)
    assert proof["circles_mm"]["BZ1_SOUND_1"] == pytest.approx([68, 20, 1.6], abs=0.00055)
    assert len([k for k in proof["circles_mm"] if k.startswith("BZ1_")]) == 7


def test_cold_only_preserves_project_header(tmp_path):
    rows = _rows()
    rows[0][1]["uuid"] = "abcdef1034567890"
    rows[0][0]["ticket"] = 1234
    template = _write(tmp_path / "template.epan2", rows)
    original = template.read_bytes()
    dest = tmp_path / "cold"
    result = synthesize(dest, template=template)
    assert result["requires_native_png"] and not result["for_fabrication"]
    output = dest / "CareCore-Overlay.epan2"
    payload = output.read_bytes()
    assert b"\r" not in payload and payload.endswith(b"|\n")
    assert parse_record(payload.decode("utf8").splitlines()[0]) == rows[0]
    assert all(r.endswith(b"|") for r in payload.splitlines())
    with pytest.raises(FileExistsError):
        synthesize(dest, template=template)
    assert output.read_bytes() == payload and template.read_bytes() == original


@pytest.mark.parametrize("mutation", [
    "legacy_singular_transform", "old_triple_path", "shape_moved", "rectangular",
    "font_unit", "incorrect_status_text", "print_covers_window", "hidden_ack", "reversed_hole",
    "short_buzz_array", "oversized_m3", "missing_led_opacity", "zero_ink", "duplicate_id",
])
def test_malformed_panel_is_not_silently_accepted(tmp_path, mutation):
    rows = deepcopy(_rows())
    items = {b["name"]: b for h, b in rows if h["type"] in ("POLY", "STRING")}
    if mutation == "legacy_singular_transform":
        items["BoardOutline"]["matrix"] = [1, 0, 0, 1, 0, 0]
    elif mutation == "old_triple_path":
        q = items["M3_HOLE_1"]
        q["ploys"] = [q["ploys"]]
    elif mutation == "shape_moved":
        items["ACK_BUN"]["matrix"][2] = 10
    elif mutation == "rectangular":
        items["BoardOutline"]["ploys"] = [[0, 0, "L", 334.646, 0, 334.646, 236.22, 0, 236.22, "Z"]]
    elif mutation == "font_unit":
        items["Acknowledge"]["fontSize"] = 4
    elif mutation == "incorrect_status_text":
        items["NormalState"]["value"] = "ALERT"
    elif mutation == "print_covers_window":
        del items["PrintField"]["ploys"][5]
    elif mutation == "hidden_ack":
        items["ACK_FACE"]["visible"] = False
    elif mutation == "reversed_hole":
        items["SAFE_RING"]["ploys"][1][7] = 1
    elif mutation == "short_buzz_array":
        rows = [(h, b) for h, b in rows if b.get("name") != "BZ1_SOUND_7"]
    elif mutation == "oversized_m3":
        items["M3_HOLE_2"]["ploys"][0][3] += 1
    elif mutation == "missing_led_opacity":
        items["LED1_SAFE_WINDOW"]["transPrint"] = 1
    elif mutation == "zero_ink":
        items["ALERT_RING"]["displayFill"] = False
    elif mutation == "duplicate_id":
        rows[9][0]["id"] = rows[8][0]["id"]
    else:
        raise AssertionError(mutation)
    with pytest.raises(ValueError):
        review_panel(_write(tmp_path / "mutated.epan2", rows))
