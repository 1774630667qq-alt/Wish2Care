import pytest
from wish2care.pareto import pareto_candidates

def test_real_ngspice_bundle_is_green(pytest_reuse, tmp_path):
    assert pytest_reuse.verify_circuits(output_dir=tmp_path)["ok"]

def test_eolr_has_four_measured_states(pytest_reuse, tmp_path):
    result = pytest_reuse.verify_circuits(output_dir=tmp_path)["eolr"]
    assert set(result["states_v"]) == {"SHORT", "PANIC", "ARMED", "OPEN"}

def test_ct_cutoff_is_measured(pytest_reuse, tmp_path):
    result = pytest_reuse.verify_circuits(output_dir=tmp_path)["ct"]
    assert result["ok"] and result["rows"]

def test_ups_minimum_is_from_vector(pytest_reuse, tmp_path):
    result = pytest_reuse.verify_circuits(output_dir=tmp_path)["ups"]
    assert result["ok"] and result["v3v3_min_v"] >= 3.15

@pytest.mark.parametrize("candidate", pareto_candidates())
def test_pareto_candidates_have_computed_metrics(candidate):
    assert candidate["cost_rmb"] > 0 and candidate["runtime_days"] > 0 and "dropout_mv" in candidate

def test_ams1117_is_rejected_by_dropout():
    candidate = next(item for item in pareto_candidates() if item["ldo"] == "reg_3v3")
    assert not candidate["feasible"] and candidate["rejection_reason"]

def test_pareto_report_has_frontier(pytest_reuse):
    report = pytest_reuse.pareto_report()
    assert report["nondominated"] and report["spice"]["ok"]
