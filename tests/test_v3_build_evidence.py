"""Failure boundaries for the read-only firmware evidence gate, without PlatformIO."""
from hashlib import sha256
import json
from pathlib import Path

import pytest

from wish2care.v3 import build_evidence as evidence
from wish2care.v3.firmware_gen_v3 import generate_family_firmware, run_host


def _board(name, node, kind, pins):
    return {"board_id": name, "zone": name, "node_id": node, "gpio": pins,
            "modules": [{"board_id": name, "module": kind, "instance_id": name, "candidate": kind,
                         "gpio": pins, "ledc_timer": None}]}


@pytest.fixture(scope="module")
def joint_host(tmp_path_factory):
    root = tmp_path_factory.mktemp("evidence")
    boards = [_board("bell", 5, "HumanAck", {"ACK_BTN": 33}),
              _board("pull", 2, "SupervisedLoop", {"EOLR_ADC": 36})]
    family = {"status": "sat", "boards": boards, "links": [
        {"source": "pull", "target": "bell", "protocol": "ESP-NOW"}]}
    generated = generate_family_firmware(family, root)
    masks = {"bell": {"RADIO_PEERS": 2}, "pull": {"RADIO_PEERS": 16}}
    core = {key: sha256((evidence._CORE / key).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for key in ("care_v3.c", "care_v3.h")}
    host = run_host(root, log_path=root / "host.log")
    assert host["ok"], host
    return root, family, generated, masks, core, host


def test_host_counters_are_bound_to_exercised_nodes(joint_host):
    root, family, manifest, masks, core, host = joint_host
    source = evidence._sources(root, manifest, family, masks, core)
    evidence._log(host, root / "host.log")
    evidence._host(host, source, family["boards"], masks)
    for key in ("cases", "heartbeats", "acks", "events", "checks"):
        counts = {**host["counts"], key: 0}
        # A matching, rewritten stdout alone cannot make a lost handshake pass.
        stdout = " ".join(f"{k}={v}" for k, v in counts.items())
        with pytest.raises(ValueError, match="coverage|heartbeat"):
            evidence._host({**host, "counts": counts, "stdout": stdout}, source, family["boards"], masks)
    with pytest.raises(ValueError, match="stdout"):
        evidence._host({**host, "stdout": host["stdout"] + " acks=0"}, source, family["boards"], masks)


def test_sources_reject_different_solved_ir_and_wrong_build_id(joint_host):
    root, family, manifest, masks, core, _ = joint_host
    changed = dict(family, boards=[family["boards"][0], _board("pull", 2, "SupervisedLoop", {"EOLR_ADC": 34})])
    with pytest.raises(ValueError, match="pin definitions"):
        evidence._sources(root, manifest, changed, masks, core)
    changed = dict(family, boards=[family["boards"][0], _board("pull", 2, "WaterSense", {"EOLR_ADC": 36})])
    with pytest.raises(ValueError, match="module table"):
        evidence._sources(root, manifest, changed, masks, core)
    with pytest.raises(ValueError, match="build ID"):
        evidence._sources(root, manifest, family, masks, {**core, "care_v3.c": "0" * 64})
    missing = {k: v for k, v in manifest["sources_sha256_lf"].items() if k != "bell/main.cpp"}
    with pytest.raises(ValueError, match="manifest"):
        evidence._sources(root, {**manifest, "sources_sha256_lf": missing}, family, masks, core)


def test_warning_is_recounted_even_with_updated_log_digest(tmp_path):
    path = tmp_path / "platformio.log"
    raw = b"main.cpp:20:3: warning: unused variable\r\n"
    path.write_bytes(raw)
    report = dict(status="pass", ok=True, warnings=0, returncode=0, log_path=str(path), log_sha256=sha256(raw).hexdigest())
    with pytest.raises(ValueError, match="warning"):
        evidence._log(report, path)
    with pytest.raises(ValueError, match="misattributed"):
        evidence._log(report, tmp_path / "host.log")


def _record(directory: Path, kind: str, content: bytes):
    path = directory / f"firmware.{kind}"
    path.write_bytes(content)
    return {f"{kind}_path": str(path), f"{kind}_bytes": len(content),
            f"{kind}_header": content[:16].hex(), f"{kind}_sha256": sha256(content).hexdigest()}


def test_wrong_board_wrong_pair_and_missing_image_are_rejected(tmp_path):
    # Minimal header fragments only exercise rejection paths, never qualify a build.
    digest = "1" * 64
    app = bytearray(256)
    app[:2] = b"\xe9\x06"
    app[32:36] = b"\x32\x54\xcd\xab"
    app[0xb0:0xd0] = bytes.fromhex("a" * 64)
    app.extend(f"W2C_V3_BUILD_ID={digest}".encode())
    record = _record(tmp_path, "bin", app)
    with pytest.raises(ValueError, match="ELF/BIN pair"):
        evidence._image({**record, "elf_sha256": "b" * 64}, tmp_path, "bin", digest)
    with pytest.raises(ValueError, match="source build ID"):
        evidence._image({**record, "elf_sha256": "a" * 64}, tmp_path, "bin", "2" * 64)
    with pytest.raises(ValueError, match="image owner"):
        evidence._image(record, tmp_path / "other", "bin", digest)
    with pytest.raises(FileNotFoundError):
        evidence._image({"elf_path": str(tmp_path / "firmware.elf")}, tmp_path, "elf", digest)
    wrong_arch = _record(tmp_path, "elf", b"\x7fELF\x02\x01\x01" + bytes(256))
    with pytest.raises(ValueError, match="ELF header"):
        evidence._image(wrong_arch, tmp_path, "elf", digest)


def test_gate_cannot_pass_with_missing_or_blocked_topologies():
    families = {key: {} for key in ("T1", "T2", "T3", "T4")}
    report = dict(ok=True, status="pass", schema="wish2care.v3-firmware-builds/v1", topologies={"T1": {}})
    result = evidence.verify_builds(report, families)
    assert not result["ok"] and "T4" in result["error"]
    result = evidence.verify_builds({**report, "status": "blocked"}, families)
    assert not result["ok"] and "qualification" in result["error"]
    assert json.loads(json.dumps(result)) == result
