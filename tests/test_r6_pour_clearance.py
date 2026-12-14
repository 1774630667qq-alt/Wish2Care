from pathlib import Path

import pytest

from tools.eda_boundary import pour_clearance as copper

BOARDS = Path(__file__).resolve().parents[1] / "designs/staging/care_mesh_pro_v2/pcb"


@pytest.mark.parametrize("board, lower, counts", [
    (1, 6.099300, (608, 192)),
    (2, 6.099300, (285, 63)),
    (3, 6.036975, (394, 124)),
])
def test_both_poured_faces_against_raw_conductors(board, lower, counts):
    report = copper.measure_pours(BOARDS / f"PCB{board}.epcb2")
    top, bottom = (report["layers"][n] for n in (1, 2))
    assert report["ok"] and (top["checked"], bottom["checked"]) == counts
    assert top["lower_mil"] == pytest.approx(lower, abs=1e-6)
    assert bottom["lower_mil"] == pytest.approx(6.099300, abs=1e-6)
    if board == 2:
        assert bottom["spokes"] == 0 and bottom["islands"] == 2


def test_larger_foreign_via_consumes_clearance(monkeypatch):
    pcb = BOARDS / "PCB1.epcb2"
    rows = copper.effective_records(pcb, "PCB")
    via, = [v for h, v in rows if h.get("id") == "79b18fde45abe9c7"]
    via["viaDiameter"] += 0.25
    monkeypatch.setattr(copper, "effective_records", lambda *_: rows)
    result = copper.measure_pours(pcb)
    assert not result["ok"] and result["layers"][1]["lower_mil"] < 6


def test_declared_pour_without_actual_result_is_rejected(monkeypatch):
    pcb = BOARDS / "PCB3.epcb2"
    rows = [(h, v) for h, v in copper.effective_records(pcb, "PCB") if h["type"] != "POURED"]
    monkeypatch.setattr(copper, "effective_records", lambda *_: rows)
    with pytest.raises(ValueError, match="missing actual copper"):
        copper.measure_pours(pcb)
