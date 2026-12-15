import binascii
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from wish2care.toolchain import assert_non_c_drive, toolchain_root
from wish2care.v3.cosim_bridge import Host


@pytest.fixture(scope="module")
def host():
    with Host() as node:
        yield node


def test_warm_replay_real_frames_and_power_feedback(host):
    def replay():
        host.reset(eolr=True, power=True)
        return [host.tick(t, eolr_mv=2200, vbus_mv=vbus, battery_mv=1950)
                for t, vbus in [(0, 1740), (10000, 1740), (20000, 1740),
                                (139999, 1739), (140000, 1739), (220000, 1740)]]

    trace = replay()
    assert replay() == trace
    first, quiet, event, loss, silent, restored = trace
    assert first["frame_kind"] == 1 and first["radar_gate"] and not first["peripherals_shed"]
    assert not quiet["frame_hex"] and not quiet["frame_kind"] and not quiet["confirmed"]
    assert event["state"] == "CARE_V3_OPEN" and event["confirmed"] and event["stable_frames"] == 3
    assert event["frame_kind"] == 2 and event["alarm"] and event["duty_permille"] == 600
    assert event["active_events"] == event["pending_events"] == event["frame_events"] == host.loop_events["OPEN"]
    wire = bytes.fromhex(event["frame_hex"])
    assert len(wire) == 38 and wire[:4] == bytes((0xC7, 3, 1, 2))
    assert int.from_bytes(wire[14:16], "little") == 3900
    assert int.from_bytes(wire[20:24], "little") == 4
    assert int.from_bytes(wire[-2:], "little") == binascii.crc_hqx(wire[:-2], 0xffff)
    assert all(step["battery_pulse"] and not step["battery_gate"] for step in trace)
    assert loss["peripherals_shed"] and not loss["radar_gate"] and loss["duty_permille"] == 120
    assert loss["buzzer"] and not silent["buzzer"] and restored["buzzer"] and restored["radar_gate"]
    host.reset()
    idle = host.tick(0)
    assert not any(idle[k] for k in ("alarm", "battery_pulse", "duty_permille", "buzzer", "radar_gate"))


def test_host_isolation_and_temporary_cleanup(host, monkeypatch):
    host.reset(eolr=True)
    host.tick(0, eolr_mv=700)
    base = assert_non_c_drive(toolchain_root(ci=os.environ.get("CI") == "true") / "tmp")
    with TemporaryDirectory(dir=base) as root:
        monkeypatch.setenv("WISH2CARE_TOOLCHAIN_ROOT", root)
        with pytest.raises(ValueError, match="microseconds"):
            with Host() as other:
                other.reset(eolr=True)
                for t in (0, 10000, 20000):
                    alarm = other.tick(t, eolr_mv=0)
                assert alarm["state"] == "CARE_V3_SHORT" and alarm["alarm"]
                assert host.tick(10000, eolr_mv=700)["stable_frames"] == 2
                assert host.tick(20000, eolr_mv=700)["state"] == "CARE_V3_PANIC"
                exe, = Path(root, "tmp").glob("v3-cosim-*/cosim*")
                assert sha256(exe.read_bytes()).hexdigest() == other.proof["executable_sha256"]
                other.tick(19999)
        assert not any(Path(root, "tmp").iterdir())


def test_sync_charges_only_requested_windows(host):
    host.reset(ct="sync")
    high = [1150, 2150] * 8
    low = host.tick(0, lo=[1650] * 16, hi=[0] * 16)
    assert low["blocked_us"] == 20000 and low["ct_valid"] and not low["ct_high"]
    switched = host.tick(20000, lo=[0] * 16, hi=high)
    assert switched["blocked_us"] == 40000 and switched["ct_high"] and switched["ct_valid"]
    assert switched["watts"] == pytest.approx(2200) and switched["risk_windows"] == 1
    failed = host.tick(60000, lo=[0] * 16, hi=[0] * 16)
    assert failed["blocked_us"] == 40000 and not failed["ct_valid"] and failed["alarm"]


def test_async_tick_cannot_consume_a_future_window(host):
    host.reset(ct="async", eolr=True)
    for i in range(1, 17):
        host.sample(i * 1250, 0, 1650)
    pending = host.tick(20000, eolr_mv=700)
    assert pending["ct_pending_high"] and not pending["ct_valid"] and pending["blocked_us"] == 0
    for i in range(17, 32):
        host.sample(i * 1250, 0, 1150 if i % 2 else 2150)
    before = host.tick(39999, eolr_mv=700)
    assert before["sample_count"] == 15 and not before["ct_valid"] and before["blocked_us"] == 0
    host.sample(40000, 0, 2150)
    result = host.tick(40000, eolr_mv=700)
    assert result["ct_high"] and result["ct_valid"] and not result["ct_pending_high"]
    assert result["blocked_us"] == 0 and result["state"] == "CARE_V3_PANIC"
    assert result["watts"] == pytest.approx(2200) and result["rms_mv"] == pytest.approx(500)
    assert result["risk_windows"] == 1 and not result["persistent_load_risk"]
    assert host.tick(41000)["risk_windows"] == 1
    stale = host.tick(50000)
    assert not stale["ct_valid"] and stale["risk_windows"] == 0 and stale["blocked_us"] == 0


def test_invalid_inputs_do_not_advance_the_node(host):
    host.reset(eolr=True, ct="sync")
    with pytest.raises(ValueError):
        host.tick(10000, lo=[0] * 16, hi=[0] * 15)
    with pytest.raises(ValueError):
        host.sample(10000, 0, 0)
    host.reset(eolr=True, ct="async")
    for bad in (True, 123.0, "0\nT 0 0 0 0", -1, 65536):
        with pytest.raises(ValueError):
            host.sample(10000, bad, 1000)
    with pytest.raises(ValueError):
        host.tick(10000, lo=[0] * 16, hi=[0] * 16)
    first = host.tick(0, eolr_mv=2200)
    assert first["stable_frames"] == 1 and first["sample_count"] == 0
