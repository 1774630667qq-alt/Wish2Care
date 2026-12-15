import os
from pathlib import Path
import subprocess
import tempfile

from wish2care.toolchain import toolchain_root
from wish2care.v3.core_build import CORE, core_qualification


def test_incremental_ct_sampling_and_reference_calibration():
    base = toolchain_root(ci=os.environ.get("CI") == "true").resolve() / "tmp"
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="v3-ct-", dir=base) as work:
        env = dict(os.environ, TEMP=work, TMP=work, TMPDIR=work)
        binary = Path(work) / ("probe.exe" if os.name == "nt" else "probe")
        source = Path(__file__).resolve().with_name("v3_ct_sampling.c")
        subprocess.run(["gcc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-pedantic", "-I", CORE,
                        CORE / "care_v3.c", source, "-lm", "-o", binary], cwd=work, env=env,
                       check=True, timeout=30)
        subprocess.run([binary], cwd=work, env=env, check=True, timeout=10)


def test_gpio_level_occupancy_alarm_and_mesh_scenarios():
    report = core_qualification()
    assert report["ok"], report.get("error", report)
    passed = {case["name"] for case in report["scenarios"] if case["ok"]}
    assert {
        "standalone_minimal_hal",
        "bathroom_vacancy_never_means_away", "explicit_two_step_away", "alarm_blocks_away",
        "entryway_sequence", "sensor_warmup_and_power_loss", "lease_stale_and_two_heartbeat_recovery",
        "queued_recovery_requires_new_departure",
        "boot_generation_blocks_replay", "frame_crc_and_wire_roundtrip", "multiple_pull_loops_and_cadence",
        "multiple_ct_ranges_and_crest_factor", "broadcast_ack_targets_current_event",
        "away_broadcast_and_presence_exit", "six_instances_and_real_board_pin_contracts",
    } <= passed
