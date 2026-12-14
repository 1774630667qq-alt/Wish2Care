"""Mechanical checks against the native carrier, board outlines and silk plots."""
from collections import Counter

import pytest

from tools.eda_boundary.native_records import effective_records
from tools.eda_boundary.release_assets import _gerber_members, _panel_geometry, _silk_check, gerber
from tools.verify_release_closure import ARTIFACTS, STAGING

BOARD = STAGING / "pcb/PCB1.epcb2"
PANEL = STAGING / "panel/CareCore-Overlay.epan2"


def test_panel_reconciles_die_and_real_pcb_anchors():
    result = _panel_geometry(effective_records(PANEL, "PANEL"), BOARD)
    assert result["canvas"] == ["200mm", "300mm"]
    assert result["finished_mm"] == pytest.approx([85, 60], abs=.05)
    assert result["layers"] == [1, 2, 3, 4, 7] and result["primitives"] >= 25
    assert not result["clamp_intrusion"]
    assert {"SW1", "LED1", "LED2", "BZ1", *(f"M3_HOLE_{i}" for i in range(1, 5))} <= result["anchor_error_mm"].keys()
    assert max(result["anchor_error_mm"].values()) <= .1


@pytest.mark.parametrize("name", ["M3_HOLE_3", "LED1_SAFE_WINDOW", "ACK_BUN", "BZ1_SOUND_4"])
def test_shifted_aperture_fails_registration(name):
    records = effective_records(PANEL, "PANEL")
    part, = [v for h, v in records if v.get("name") == name]
    part["matrix"][2] += .5  # 0.127 mm
    with pytest.raises(ValueError, match="registration"):
        _panel_geometry(records, BOARD)


@pytest.mark.parametrize("kind", ["sheet", "open", "scale", "clamp", "glyph"])
def test_closure_and_clamp_checks_cannot_be_satisfied_by_order_dimensions(kind):
    records = effective_records(PANEL, "PANEL")
    outline, = [v for h, v in records if v.get("name") == "BoardOutline"]
    if kind == "sheet":
        canvas, = [v for h, v in records if h["type"] == "CANVAS"]
        canvas["width"] = "85mm"
    elif kind == "open":
        outline["ploys"][0].pop()
    elif kind == "scale":
        outline["matrix"][0] = 1.1
    elif kind == "clamp":
        outline["matrix"] = [1, 0, -215, 0, 1, -460]
    else:
        text, = [v for h, v in records if v.get("name") == "Debug"]
        text["matrix"] = [1, 0, 30, 0, 1, 30]
    with pytest.raises(ValueError):
        _panel_geometry(records, BOARD)


@pytest.mark.parametrize("index, board, overhang", [
    (1, "CareCore-Hub", {"J1": 3, "J5": 3}),
    (2, "CareSentinel-Wet", {}),
    (3, "CarePager-Mate", {"J1": 3}),
])
def test_only_standard_mating_lips_can_overhang(index, board, overhang):
    report = gerber(ARTIFACTS / f"{board}-gerber.zip", board=STAGING / f"pcb/PCB{index}.epcb2")
    assert report["ok"], report["invalid_or_missing"]
    silk = report["silkscreen"]
    assert silk["strokes"]["GTO/Text"] > 0
    assert Counter(row["ref"] for row in silk["mating_lips"]) == overhang
    for row in silk["mating_lips"]:
        assert row["stroke_mm"] == .254
        assert row["overhang_mm"] == {"J1": .4445, "J5": 1.75768}[row["ref"]] <= 2


@pytest.fixture(scope="module")
def plots():
    errors = []
    members = _gerber_members(ARTIFACTS / "CareCore-Hub-gerber.zip", errors)
    assert not errors
    return members


@pytest.mark.parametrize("suffix, needle, replacement", [
    ("GKO", b"X8500000", b"X8500100"),
    ("GTO", b"X-31750", b"X-31751"),
    ("GTO", b"G04 PolygonModel Start*", b"G04 Text Start*"),
    ("GTO", b"G04 Rect Start*", b"G54D12*\nG01X-31750Y967994D02*\nG01X-31750Y1832102D01*\nG04 Rect Start*"),
    # Both endpoints inside the board. Half of a 0.254 mm stroke still crosses the edge.
    ("GTO", b"G04 Text End*", b"G54D12*\nG01X100Y30000D02*\nG01X100Y40000D01*\nG04 Text End*"),
    # Both endpoints inside the board. A semicircle crosses the left edge between them.
    ("GBO", b"M02*", b"G01X30000Y30000D02*\nG02X30000Y110000I0J40000D01*\nM02*"),
])
def test_gerber_unapproved_strokes_fail(plots, suffix, needle, replacement):
    filename, = [name for name in plots if name.endswith("." + suffix)]
    source = plots[filename]
    assert needle in source
    with pytest.raises(ValueError):
        _silk_check({**plots, filename: source.replace(needle, replacement, 1)}, BOARD)
