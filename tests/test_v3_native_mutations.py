"""Source-to-rule failures must be distinguishable from absent evidence."""
import hashlib
import json

import pytest

from wish2care.v3.contracts import ConnectorContract, ExternalLoadContract
from wish2care.v3.mutations import FIRMWARE, STAGE, mutation_qualification
from wish2care.v3.native import CATALOG_TO_LCSC, parse_native_epcb2
from wish2care.v3.native_rules import audit_native_rule


@pytest.mark.parametrize("index,pads,nc", [(1, 229, 38), (2, 122, 35), (3, 164, 33)])
def test_native_pad_identity_and_copper(index, pads, nc):
    board = parse_native_epcb2(STAGE / "pcb" / f"PCB{index}.epcb2")
    assert len(board.pad_net_records) == pads
    assert sum(not r["net"] for r in board.pad_net_records.values()) == nc
    assert all(CATALOG_TO_LCSC[p["catalog_id"]] == p["lcsc_id"] for p in board.components.values())
    assert {k["layer"] for k in board.keepouts if k["locked"]} == {1, 2}
    assert {p["layer"] for p in board.pours if p["net"] == "GND" and p["pour_fill"]} == {1, 2}
    assert all(isinstance(c, ConnectorContract) for c in board.connectors.values())
    if index == 2:
        assert board.components["J5"]["catalog_id"] == "conn_xh_4p"
        radar = board.loads["J5"]
        assert isinstance(radar, ExternalLoadContract)
        assert radar.connector == board.connectors["J5"]
        assert (radar.supply_net, radar.return_net, radar.input_voltage_v) == ("VBAT", "RADAR_RETURN", (4.5, 5.5))
        assert radar.connector.signal_nets == ("RADAR_OUT",)
        assert "J2" not in board.loads


def test_missing_even_unconnected_pad_blocks_audit(tmp_path):
    lines = (STAGE / "pcb/PCB2.epcb2").read_bytes().splitlines(keepends=True)
    empty = next(line for line in lines if b'"type":"PAD_NET"' in line and b'"padNet":""' in line)
    lines.remove(empty)
    broken = tmp_path / "lost-pad.epcb2"
    broken.write_bytes(b"".join(lines))
    result = audit_native_rule("SBH-011", broken, FIRMWARE, "caresentinel_wet")
    assert result["status"] == "BLOCKED" and "PAD_NET" in result["reason"]
    assert not result["executed"] and not result["detected"]


def test_missing_project_cannot_pass_by_empty_matrix(tmp_path):
    result = mutation_qualification(stage=tmp_path)
    assert result["status"] == "BLOCKED" and not result["ok"] and result["score_percent"] == 0
    assert {row["rule"] for row in result["mutations"]} == {f"SBH-{i:03}" for i in range(1, 12)}
    assert all(row["status"] == "BLOCKED" and not row["detected"] for row in result["mutations"])


def test_real_mutant_requires_clean_control_and_fresh_rule_failure():
    result = mutation_qualification()
    assert result["ok"], result.get("reason", result["mutations"])
    assert result["score_percent"] == 100
    assert len(json.dumps(result, allow_nan=False).encode()) <= 500_000
    expected = {f"SBH-{i:03}" for i in range(1, 12)}
    assert {row["rule"] for row in result["negative_cases"] if row["status"] == "PASS"} == expected
    assert {row["rule"] for row in result["mutations"] if row["killed"]} == expected
    assert {row["rule"] for row in result["historical"] if row["detected"]} == {"SBH-001", "SBH-011"}
    for row in result["mutations"]:
        assert all(row[key] for key in ("applicable", "inputs_complete", "executed", "detected"))
        assert row["before_sha256"] != row["after_sha256"]
        root = STAGE / "pcb" if row["file"].endswith(".epcb2") else FIRMWARE
        assert hashlib.sha256((root / row["file"]).read_bytes()).hexdigest() == row["original_sha256"]
    assert {row["rule"] for row in result["blocked"]} >= {"SBH-007", "SBH-010", "SBH-011"}
    for row in result["blocked"]:
        assert row["status"] == "BLOCKED" and not any(row[k] for k in ("inputs_complete", "executed", "detected"))
