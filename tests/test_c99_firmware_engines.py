from pathlib import Path
import json

def test_c99_assertion_report_is_green():
    report = Path("artifacts/eda_boundary_probe/024-m1-m5-real-closure/c99-host-assertions-report.json")
    assert report.is_file() and json.loads(report.read_text())["ok"]

def test_generated_family_uses_real_hal():
    manifest = json.loads(Path("firmware/care_mesh_pro/generation.json").read_text())
    assert all(item["hal"] == "hal_esp32.c" for item in manifest["boards"])

def test_generated_sources_are_distinct():
    manifest = json.loads(Path("firmware/care_mesh_pro/generation.json").read_text())
    files = [Path("firmware/care_mesh_pro/src") / item["source"] for item in manifest["boards"]]
    assert len({file.read_text() for file in files}) == 3

def test_platformio_does_not_filter_sim_hal():
    text = Path("firmware/care_mesh_pro/platformio.ini").read_text()
    assert "hal_sim_host.c" not in text and "hal_esp32.c" in text

def test_board_pin_headers_exist():
    assert len(list(Path("firmware/care_mesh_pro").glob("*/src/board_pins.h"))) == 3
