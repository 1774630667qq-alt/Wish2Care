import pytest
from wish2care.spice_verifier import verify_circuits, verify_eolr_scan, verify_ct_frontend, verify_ups_transient
from wish2care.pareto import build_pareto_report, pareto_candidates

def test_real_ngspice_bundle_is_green():
    assert verify_circuits(output_dir="D:/Wish2Care_Toolchains/tmp/tests")["ok"]

def test_eolr_has_four_measured_states():
    result = verify_eolr_scan(output_dir="D:/Wish2Care_Toolchains/tmp/tests")
    assert set(result["states_v"]) == {"SHORT", "PANIC", "ARMED", "OPEN"}

def test_ct_cutoff_is_measured():
    result = verify_ct_frontend(output_dir="D:/Wish2Care_Toolchains/tmp/tests")
    assert result["ok"] and result["rows"]

def test_ups_minimum_is_from_vector():
    result = verify_ups_transient(output_dir="D:/Wish2Care_Toolchains/tmp/tests")
    assert result["ok"] and result["v3v3_min_v"] >= 3.15

@pytest.mark.parametrize("candidate", pareto_candidates())
def test_pareto_candidates_have_computed_metrics(candidate):
    assert candidate["cost_rmb"] > 0 and candidate["runtime_days"] > 0 and "dropout_mv" in candidate

def test_ams1117_is_rejected_by_dropout():
    candidate = next(item for item in pareto_candidates() if item["ldo"] == "reg_3v3")
    assert not candidate["feasible"] and candidate["rejection_reason"]

def test_pareto_report_has_frontier():
    report = build_pareto_report()
    assert report["nondominated"] and report["spice"]["ok"]
