from pathlib import Path
import json
import subprocess

def test_c99_assertion_report_is_green():
    report = Path("artifacts/eda_boundary_probe/024-m1-m5-real-closure/c99-host-assertions-report.json")
    assert report.is_file() and json.loads(report.read_text())["ok"]

def test_generated_family_uses_real_hal():
    manifest = json.loads(Path("firmware/care_mesh_pro/generation.json").read_text())
    assert all(item["hal"] == "hal_esp32.c" for item in manifest["boards"])

def test_generated_sources_are_distinct():
    manifest = json.loads(Path("firmware/care_mesh_pro/generation.json").read_text())
    root = Path("firmware/care_mesh_pro")
    assert not (root / "src").exists()
    files = [root / item["entry_source"] for item in manifest["boards"]]
    assert all(item["entry_source"] == item["source"] == item["path"] + "/src/main.cpp"
               for item in manifest["boards"])
    assert len(files) == len({file.read_text(encoding="utf-8") for file in files}) == 3
    for path in files:
        assert "void loop(" in path.read_text(encoding="utf-8")
        assert {p.name for p in path.parent.iterdir()} == {"main.cpp", "board_pins.h"}

def test_platformio_does_not_filter_sim_hal():
    text = Path("firmware/care_mesh_pro/platformio.ini").read_text()
    assert "hal_sim_host.c" not in text and "hal_esp32.c" in text

def test_board_pin_headers_exist():
    assert len(list(Path("firmware/care_mesh_pro").glob("*/src/board_pins.h"))) == 3


def test_hub_loop_uses_vbus_divider_and_dedicated_guide_pwm(tmp_path):
    """Exercise the production Hub entry point on the host with real C modules."""
    root = Path("firmware/care_mesh_pro").resolve()
    common, hub = root / "common", root / "carecore_hub/src"
    sim = Path("wish2care/firmware_templates/common").resolve()
    driver = tmp_path / "check.cpp"
    driver.write_text('''
#include <cassert>
#include "board_pins.h"
extern "C" {
#include "hal_sim_host.h"
}
void setup();
void loop();
int main() {
    setup();
    sim_set_adc(PIN_CT_LO_ADC, 1320);
    sim_set_adc(PIN_EOLR1_ADC, 1200);
    sim_set_adc(PIN_EOLR2_ADC, 1200);
    sim_set_adc(PIN_BAT_ADC, 2000);
    sim_set_adc(PIN_VBUS_SENSE_ADC, 1739);  // 4347.5 mV at VBUS
    loop();
    assert(sim_duty(1) == 120 && sim_duty(0) == 0);
    sim_set_adc(PIN_BAT_ADC, 1500);
    loop();
    assert(sim_duty(1) == 120 && sim_duty(0) == 0);
    sim_set_adc(PIN_VBUS_SENSE_ADC, 1740);  // 4350 mV restores external supply
    loop();
    assert(sim_duty(1) == 0 && sim_duty(0) == 0);
    sim_set_adc(PIN_EOLR1_ADC, 600);
    loop(); loop(); loop();
    assert(sim_duty(0) > 0 && sim_duty(1) == 600);
    sim_set_adc(PIN_VBUS_SENSE_ADC, 0);
    loop();
    assert(sim_duty(0) > 0 && sim_duty(1) == 120);
}
''', encoding="utf-8")
    flags = ["-Wall", "-Wextra", "-Werror", "-I", str(common), "-I", str(sim), "-I", str(hub)]
    sources = [sim / "hal_sim_host.c", *(common / f"care_{m}.c" for m in
               ("mesh_link", "ct_appliance", "eolr_safety", "ups_blackout"))]
    subprocess.run(["gcc", "-std=c99", "-c", *flags, *sources], cwd=tmp_path, check=True)
    exe = tmp_path / "hub.exe"
    subprocess.run(["g++", "-std=c++11", *flags, hub / "main.cpp", driver,
                    *sorted(tmp_path.glob("*.o")), "-lm", "-o", exe], cwd=tmp_path, check=True)
    subprocess.run([exe], cwd=tmp_path, check=True)
