"""Host execution, pin provenance and evidence checks for the firmware emitter."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from wish2care.v3 import firmware_gen_v3
from wish2care.v3.benchmarks import BENCHMARK_TEXTS
from wish2care.v3.firmware_gen_v3 import firmware_qualification, generate_family_firmware, run_host


@pytest.fixture(scope="module", params=tuple(BENCHMARK_TEXTS))
def family(request):
    from wish2care.v3.synthesizer import synthesize_family

    solution = synthesize_family(BENCHMARK_TEXTS[request.param])
    assert solution["status"] == "sat", solution
    return request.param, solution


def test_real_joint_host(family, tmp_path):
    label, ir = family
    manifest = generate_family_firmware(ir, tmp_path)
    report = run_host(tmp_path)
    assert report["ok"] and report["warnings"] == 0, report
    counts = report["counts"]
    assert counts["nodes"] == int(label[1:])
    assert counts["cases"] == sum(1 for b in ir["boards"] for role in b["gpio"]
                                  if role == "WATER_ADC" or role.startswith("EOLR_ADC"))
    if counts["nodes"] > 1:
        assert counts["heartbeats"] and counts["events"] and counts["acks"]
    if label == "T2":
        for path in manifest["sources_sha256_lf"]:
            text = (tmp_path / path).read_text(encoding="utf-8")
            assert not any(word in text for word in ("RS485", "SP3485", "CT_HI", "CT_LO", "DualRangeCT", "Hub"))
    for path, digest in manifest["sources_sha256_lf"].items():
        assert sha256((tmp_path / path).read_bytes()).hexdigest() == digest


def test_noncanonical_solution_binds_compiled_hal(tmp_path):
    # A custom board and a non-default channel order cannot be obtained by
    # selecting any of the benchmark projects. Probe the linked configuration.
    gpio = {"EOLR_ADC": 36, "EOLR_ADC_2": 32}
    modules = [{"instance_id": f"pull_{index}", "module": "SupervisedLoop", "candidate": "xh",
                "gpio": {key: value}, "ledc_timer": None} for index, (key, value) in enumerate(gpio.items())]
    gpio["ACK_BTN"] = 33
    modules.append({"instance_id": "call", "module": "HumanAck", "candidate": "switch",
                    "gpio": {"ACK_BTN": 33}, "ledc_timer": None})
    ir = {"status": "sat", "links": [], "boards": [{"board_id": "custom", "zone": "hallway",
          "node_id": 5, "modules": modules, "gpio": gpio}]}
    generate_family_firmware(ir, tmp_path)
    core = Path(__file__).resolve().parents[1] / "firmware/v3_core"
    probe = '''#include "module_config.h"
int main(void) {
    care_v3_config_t c = custom_config(7);
    return !(c.node_id == 5 && c.boot_generation == 7 && c.eolr[0] == 36 && c.eolr[1] == 32
             && c.eolr[2] == -1 && c.ack == 33 && c.buzzer == -1 && c.peer_mask == 0);
}
'''
    binary = tmp_path / ("probe.exe" if os.name == "nt" else "probe")
    subprocess.run(["gcc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-I", core, "-I", tmp_path / "custom",
                    core / "care_v3.c", tmp_path / "custom/module_config.c", "-x", "c", "-", "-lm", "-o", binary],
                   input=probe, check=True, text=True, cwd=tmp_path)
    subprocess.run([binary], check=True, cwd=tmp_path)
    result = run_host(tmp_path, log_path=tmp_path / "host.log")
    assert result["ok"] and result["counts"]["cases"] == 2, result
    assert sha256(Path(result["log_path"]).read_bytes()).hexdigest() == result["log_sha256"]


def test_joint_alarm_custom_peer_ids(tmp_path):
    def board(name, node_id, role, pins):
        return {"board_id": name, "zone": name, "node_id": node_id, "gpio": dict(pins), "modules": [
            {"instance_id": name, "module": role, "candidate": role, "ledc_timer": None, "gpio": pins}]}

    ir = {"status": "sat", "boards": [board("receiver", 6, "HumanAck", {"ACK_BTN": 33}),
          board("sender", 2, "SupervisedLoop", {"EOLR_ADC": 36}),
          board("meter", 4, "DualRangeCT", {"CT_LO_ADC": 34, "CT_HI_ADC": 35}),
          board("wet", 5, "WaterSense", {"WATER_ADC": 34})],
          "links": [{"source": name, "target": "receiver", "protocol": "ESP-NOW"} for name in ("sender", "meter", "wet")]}
    radar = {"MMWAVE_OUT": 26, "MMWAVE_PWR_GATE": 25}
    ir["boards"][-1]["gpio"].update(radar)
    ir["boards"][-1]["modules"].append({"instance_id": "presence", "module": "RadarPresence", "gpio": radar,
                                          "candidate": "radar", "ledc_timer": None, "warmup_ms": 5000})
    generate_family_firmware(ir, tmp_path)
    result = run_host(tmp_path)
    assert result["ok"], result
    assert result["counts"]["acks"] and result["counts"]["events"]


@pytest.mark.parametrize('text,exit_sensor', [('入户门磁传到走廊，走廊按键确认', False),
                                              ('入户门磁、毫米波和离家确认', True)])
def test_entryway_contact_starts_without_authorizing_implicit_departure(text, exit_sensor, tmp_path):
    from wish2care.v3.synthesizer import synthesize_family

    ir = synthesize_family(text)
    entrance = next(b for b in ir['boards'] if b['zone'] == 'entryway')
    assert entrance['entryway_confirmation'] is exit_sensor
    assert ('MMWAVE_OUT' in entrance['gpio']) is exit_sensor
    generate_family_firmware(ir, tmp_path)
    result = run_host(tmp_path)
    assert result['ok'] and result['counts']['nodes'] == len(ir['boards']), result


def test_build_id_distinguishes_same_receiver_with_other_sender_wiring(tmp_path):
    def project(pin, root):
        boards = []
        for i, (name, role, gpio) in enumerate((("receiver", "ACK_BTN", 33), ("sender", "EOLR_ADC", pin)), 1):
            module = {"instance_id": name, "module": "HumanAck" if i == 1 else "SupervisedLoop",
                      "candidate": role, "ledc_timer": None, "gpio": {role: gpio}}
            boards.append({"board_id": name, "zone": name, "node_id": i, "gpio": module["gpio"], "modules": [module]})
        return generate_family_firmware({"status": "sat", "boards": boards, "links": [
            {"source": "sender", "target": "receiver", "protocol": "ESP-NOW"}]}, root)

    first = project(34, tmp_path / "first")
    second = project(35, tmp_path / "second")
    assert first["build_ids"]["receiver"] != second["build_ids"]["receiver"]
    root = tmp_path / "first"
    files = {p.relative_to(root).as_posix(): p for p in root.rglob("*") if p.is_file() and p.name != "build_id.h"}
    for name in ("care_v3.c", "care_v3.h"):
        key = f"firmware/v3_core/{name}"
        files[key] = Path(__file__).resolve().parents[1] / key
    sources = {key: sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for key, path in files.items()}
    for board in ("receiver", "sender"):
        payload = {"board_id": board, "sources_sha256_lf": sources}
        expected = sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        assert first["build_ids"][board] == expected


def test_unavailable_tools_and_unsolved_inputs_are_not_passes(monkeypatch, tmp_path):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert run_host(tmp_path)["status"] == "blocked"
    unsolved = {"status": "unsat", "unsat_core": ["budget"]}
    with pytest.raises(ValueError, match="sat"):
        generate_family_firmware(unsolved, tmp_path)
    result = firmware_qualification({"budget": unsolved})
    assert not result["ok"] and result["topologies"]["budget"]["status"] == "blocked"
    monkeypatch.setattr(firmware_gen_v3, "_base", lambda: tmp_path)
    (tmp_path / "tmp").mkdir()
    ir = {"status": "sat", "links": [], "boards": [{"board_id": "help", "zone": "hallway", "node_id": 1,
          "gpio": {"ACK_BTN": 33}, "modules": [{"instance_id": "button", "candidate": "switch",
          "module": "HumanAck", "gpio": {"ACK_BTN": 33}, "ledc_timer": None}]}]}
    result = firmware_qualification({"custom": ir}, output_dir=tmp_path / "generated")
    item = result["topologies"]["custom"]
    assert not result["ok"] and item["status"] == "blocked" and item["warnings"] is None
    assert item["platformio"]["status"] == "blocked" and not item["platformio"]["images"]
    assert Path(item["source_dir"]) == tmp_path / "generated/custom"
