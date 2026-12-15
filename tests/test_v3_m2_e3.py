"""E3 integration against the extracted hub, ngspice and a real C99 process."""
import json
import math

import pytest

from wish2care.v3.cosim_bridge import Host
from wish2care.v3.ct_experiment import run_e3
from wish2care.v3.physics_extractor import board_path, extract


@pytest.fixture(scope="module")
def report():
    hub = extract(board_path(1))
    with Host() as host:
        result = run_e3(hub, host)
    return json.loads(json.dumps(result, allow_nan=False))


def test_sync_counts_two_blocking_callbacks_and_does_not_publish_early(report):
    sync = report["sync"]
    rows = sync["timeline"]
    assert [r["sample_us"] for r in rows] == [0, 40_000, 80_000, 120_000]
    assert [r["available_us"] for r in rows] == [40_000, 80_000, 120_000, 160_000]
    assert all(r["blocked_us"] == 2 * 16 * 1_250 for r in rows)
    assert rows[0]["eolr_mv"] > 965
    assert [r["stable_frames"] for r in rows[1:]] == [1, 2, 3]
    assert all(680 <= r["eolr_mv"] <= 850 for r in rows[1:])
    # A CT alert can reach the listener before the emergency loop confirms.
    assert rows[1]["frame_kind"] == 2 and rows[1]["frame_events"] & (1 << 18)
    assert not any(r["frame_events"] & 1 for r in rows[:-1])
    assert rows[-1]["state"] == "CARE_V3_PANIC" and rows[-1]["confirmed"]
    assert rows[-1]["frame_kind"] == 2 and rows[-1]["frame_events"] & 1
    assert len(bytes.fromhex(rows[-1]["frame_hex"])) == 38
    assert sync["confirmation_latency_us"] == 118_000
    assert sync["event_latency_us"] == 158_000


def test_interleaved_panic_emitted_during_unfinished_hi_window(report):
    interleaved = report["async"]
    rows = interleaved["timeline"]
    assert [r["sample_us"] for r in rows] == list(range(0, 160_001, 10_000))
    assert all(r["sample_us"] == r["available_us"] and not r["blocked_us"] for r in rows)
    assert [r["stable_frames"] for r in rows[1:4]] == [1, 2, 3]
    assert [r["sample_count"] for r in rows[:5]] == [0, 8, 0, 8, 0]
    assert [r["ct_pending_high"] for r in rows[:5]] == [False, False, True, True, False]
    assert not any(r["ct_valid"] or r["risk_windows"] for r in rows[:4])
    assert not any(r["alarm"] or r["frame_events"] for r in rows[:3])
    panic = rows[3]
    assert panic["state"] == "CARE_V3_PANIC" and panic["confirmed"] and panic["alarm"]
    assert panic["frame_kind"] == 2 and panic["frame_events"] == 1
    assert len(bytes.fromhex(panic["frame_hex"])) == 38
    assert interleaved["confirmation_latency_us"] == interleaved["event_latency_us"] == 28_000


def test_clipped_lo_and_loaded_reference_need_physical_calibration(report):
    samples = report["adc_mv"]
    assert report["panic_us"] == 2_000
    assert samples["eolr"][1] > 965 > samples["eolr"][2]
    assert min(samples["lo"][1:17]) < 150 and max(samples["lo"][1:17]) > 2_450
    assert 150 <= min(samples["hi"]) < max(samples["hi"]) <= 2_450
    assert report["vref_pp_mv"] > 100
    assert report["raw"]["error_pct"] > 5
    assert report["raw"]["rms_mv"] > 525
    for mode in ("sync", "async"):
        measured = report[mode]
        assert measured["rms_mv"] == pytest.approx(500, rel=.05)
        assert measured["peak_factor"] == pytest.approx(math.sqrt(2), rel=.05)
        assert measured["watts"] == pytest.approx(2_200, rel=.05)
        assert measured["error_pct"] == pytest.approx(100 * abs(measured["watts"] / 2_200 - 1))


def test_ct_risk_requires_two_completed_high_range_windows_in_both_modes(report):
    async_rows = report["async"]["timeline"]
    assert all(r["risk_windows"] == 1 and not r["persistent_load_risk"] for r in async_rows[4:8])
    for index, sync in enumerate(report["sync"]["timeline"], start=1):
        interleaved = async_rows[4 * index]
        assert sync["available_us"] == interleaved["available_us"]
        for row in (sync, interleaved):
            assert row["ct_valid"] and row["ct_high"]
            assert row["risk_windows"] == min(index, 2)
            assert row["persistent_load_risk"] == (index >= 2)
        for field in ("watts", "rms_mv", "peak_factor"):
            assert sync[field] == interleaved[field]
    assert report["ok"]
