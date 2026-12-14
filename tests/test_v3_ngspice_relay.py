"""NGSPICE-Q1 integration checks, sharing one real set of CLI solves."""
import json
from itertools import pairwise

import pytest

from wish2care.v3.ngspice_relay import relay_qualification


@pytest.fixture(scope="module")
def report():
    result = relay_qualification()
    assert result["ok"], result
    return json.loads(json.dumps(result, allow_nan=False))


def test_power_loss_pwm_and_hold_up(report):
    continuous = report["continuous"]
    assert len(continuous["segments"]) == 1
    samples = continuous["samples_us"]
    before, on, off, end = (samples[t] for t in ("24900", "25060", "25200", "50000"))
    assert before["rail_v"] == pytest.approx(3.3, abs=0.01)
    assert on["storage_a"] < 0 < samples["4000"]["storage_a"]
    assert on["load_a"] > 0.15 > off["load_a"] > before["load_a"] > 0
    assert on["rail_v"] < off["rail_v"] < before["rail_v"]
    assert 0 < end["rail_v"] < end["storage_v"] - 0.26
    assert continuous["measured_duty_permille"] == pytest.approx(120, abs=0.01)
    # Charge in plus charge out for the 680 uF reservoir, independently
    # reconstructed from its voltage swing rather than the current probes.
    throughput_uc = 680 * (2 * before["storage_v"] - end["storage_v"])
    assert continuous["storage_uc"] == pytest.approx(throughput_uc, rel=0.001)


def test_restarts_cover_shifted_boundaries_and_preserve_charge(report):
    limits = {"max_3v3_error_mv": 2, "storage_error_pct": 1,
              "load_error_pct": 1, "max_sample_offset_us": 25}
    cases = report["cases"]
    cuts = [tuple(s["start_us"] for s in case["segments"][1:]) for case in cases]
    assert sorted(map(len, cuts)) == [2, 2, 4, 4]
    for size in (2, 4):
        a, b = (plan for plan in cuts if len(plan) == size)
        assert 25_000 in set(a + b) and set(a).isdisjoint(b)
    for case in cases:
        assert case["measured_duty_permille"] == pytest.approx(120, abs=0.01)
        for previous, current in pairwise(case["segments"]):
            assert previous["stop_us"] == current["start_us"]
            assert current["ic_storage_v"] == previous["end_storage_v"] > 0
            assert current["ic_3v3_v"] == previous["end_3v3_v"] > 0
        for branch in ("storage", "load"):
            key = branch + "_uc"
            expected = report["continuous"][key]
            assert case[branch + "_error_pct"] == pytest.approx(100 * abs(case[key] - expected) / expected)
        assert all(0 <= case[key] <= limit for key, limit in limits.items())
    for key in limits:
        assert report[key] == max(case[key] for case in cases)


def test_unpowered_rail_has_no_phantom_supply(report):
    zero = report["zero_power"]
    assert zero["measured_duty_permille"] == pytest.approx(120, abs=0.01)
    assert zero["max_abs_3v3_v"] == zero["storage_uc"] == zero["load_uc"] == 0.0
