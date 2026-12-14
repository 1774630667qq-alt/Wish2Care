import json
import shutil

import pytest

from wish2care.sim import mixed_signal_theater as theater
from tools import compile_c99_host


@pytest.fixture(scope="module")
def trace(tmp_path_factory):
    out = tmp_path_factory.mktemp("fleet") / "record.json"
    run = theater.run_theater(out)
    assert run["ok"], run.get("error", run.get("fleet"))
    assert json.loads(out.read_text(encoding="utf-8")) == run
    return run


def test_c_wire_matches_fixed_ccitt_vector(trace):
    core, wet, pager = trace["fleet"]["frames"]
    # Independent golden ACK: 0xE564 stored little-endian, CRC covers [0,16).
    assert pager["wire_hex"] == "C7030000010000000400740E0000000064E50000"
    for frame in (core, wet, pager, *trace["fleet"]["loop_frames"]):
        fields = theater.decode_wire(frame["wire_hex"])
        assert fields["magic"] == 0xC7
        assert {k: fields[k] for k in frame if k != "wire_hex"} == {
            k: v for k, v in frame.items() if k != "wire_hex"
        }
    assert wet["dewpoint_centi_c"] > 2000
    assert core["appliance_w"] == int(trace["acts"][2]["power_w"])


@pytest.mark.parametrize("index", [0, 2, 7, 8, 14, 16, 18])
def test_independent_decoder_rejects_corruption(index):
    raw = bytearray.fromhex("C7030000010000000400740E0000000064E50000")
    raw[index] ^= 1
    with pytest.raises(ValueError):
        theater.decode_wire(raw.hex())


def test_five_distinct_acts_and_no_fake_transmissions(trace):
    shower, outage, appliance, loops, guard = trace["acts"]
    assert all(a["ok"] for a in trace["acts"])
    assert shower["alarm_count"] == 0 and shower["mmwave_power_gate"]
    assert outage["duty_before"] > 0 == outage["duty_after"]
    assert not outage["device_lux_verified"]
    assert outage["ambient_policy_verified"] and not outage["ambient_known"]
    assert outage["peripherals_shed"] and outage["guide_duty_permille"] == 120
    assert outage["known_dim_light"] and not outage["known_bright_light"]
    assert (appliance["idle_window_us"], appliance["overload_window_us"]) == (20000, 40000)
    assert appliance["high_range"] and appliance["alert"]
    assert [x["event_mask"] for x in trace["fleet"]["loop_frames"]] == [272, 9, 65, 160]
    assert loops["stable_samples"] == 3
    assert [e["act"] for e in trace["timeline"] if e["frame"] is None] == [1, 5]
    assert guard["guard_mask"] == 31 and all(d["blocked"] for d in guard["decisions"])


def test_waveforms_are_measured_time_or_frequency_vectors(trace):
    waves = trace["waveforms"]
    for key, axis in [("ups_transient", "t_ms"), ("ct_transient", "t_ms"), ("ct_bode", "freq_hz")]:
        xs = [s[axis] for s in waves[key]]
        assert len(xs) == len(set(xs)) == 200
        assert xs == sorted(xs)
    assert waves["ct_transient"][-1]["t_ms"] == 40
    assert max(abs(v["v_3v3_zero_power"]) for v in waves["ups_transient"]) < 1e-6
    assert not any("power_w" in s for s in waves["ct_transient"])
    assert waves["ct_bode"][0]["freq_hz"] == 1 and waves["ct_bode"][-1]["freq_hz"] == 10000
    bode = waves["ct_bode"]
    assert -1 < bode[0]["phase_deg"] < 0
    assert -90 < bode[-1]["phase_deg"] < -85
    assert all(a["phase_deg"] > b["phase_deg"] for a, b in zip(bode, bode[1:]))
    cutoff = min(bode, key=lambda p: abs(p["freq_hz"] - trace["acts"][2]["ct_cutoff_hz"]))
    assert -46.0 < cutoff["phase_deg"] < -43.0 and -3.2 < cutoff["gain_db"] < -2.8
    assert [s["state"] for s in waves["eolr_staircase"]] == list(theater.STATES)


def test_policy_failure_is_not_a_hardcoded_success(monkeypatch):
    monkeypatch.setattr(theater, "plan_wish", lambda req: {"validation": {"status": "ok", "issues": []}})
    mask, decisions = theater._guard_results()
    assert not mask and not any(item["blocked"] for item in decisions)


def test_failed_solver_cannot_reuse_saved_trace(tmp_path, monkeypatch):
    monkeypatch.setattr(theater, "verify_circuits", lambda: {"ok": False})
    target = tmp_path / "stale.json"
    target.write_text('{"ok":true}')
    assert not theater.run_theater(target)["ok"]
    assert not json.loads(target.read_text())["ok"]


def test_missing_compiler_is_not_a_success(tmp_path, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda _: None)
    assert compile_c99_host.main(["--output", str(tmp_path / "missing.exe")]) != 0
