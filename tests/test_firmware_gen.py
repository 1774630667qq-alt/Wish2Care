import json
import tempfile
import unittest
from pathlib import Path

from wish2care.firmware_gen import generate_firmware
from wish2care.synthesizer import synthesize_wish


ROOT = Path(__file__).parent


class FirmwareGenerationTests(unittest.TestCase):
    def test_generated_header_matches_synthesized_pin_map(self):
        design = synthesize_wish(ROOT / "cases" / "night_care.json")
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            manifest = generate_firmware(design, output)
            header = (output / "include" / "board_pins.h").read_text(encoding="utf-8")
            for name, gpio in design.pin_map.items():
                self.assertIn(f"#define PIN_{name} {gpio}", header)
            self.assertEqual(manifest["pinMap"], design.pin_map)
            self.assertIn("care_rule_engine_step", (output / "main" / "care_rule_engine.c").read_text(encoding="utf-8"))

    def test_incremental_water_pin_is_additive_and_old_macros_are_stable(self):
        base = synthesize_wish(ROOT / "cases" / "night_care.json")
        current = synthesize_wish(ROOT / "cases" / "add_water_sensor.json")
        self.assertEqual(set(current.pin_map) - set(base.pin_map), {"WATER_LEAK_IN"})
        base_refs = {item.ref for item in base.board_spec.pcb_components}
        self.assertEqual({item.ref for item in current.board_spec.pcb_components} - base_refs, {"J3", "R3", "C5"})
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            generate_firmware(current, output)
            text = (output / "include" / "board_pins.h").read_text(encoding="utf-8")
            for name, gpio in base.pin_map.items():
                self.assertIn(f"#define PIN_{name} {gpio}", text)
            self.assertIn("#define PIN_WATER_LEAK_IN", text)

    def test_active_low_contract_and_safe_gpio_initialization_are_generated(self):
        design = synthesize_wish(ROOT / "cases" / "add_water_sensor.json")
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            generate_firmware(design, output)
            header = (output / "include" / "board_pins.h").read_text(encoding="utf-8")
            source = (output / "main" / "main.c").read_text(encoding="utf-8")
            rules = (output / "main" / "care_rule_engine.c").read_text(encoding="utf-8")
        self.assertIn("#define PIN_ACTIVE_LOW_SENSORS 1", header)
        self.assertIn("gpio_get_level(PIN_WATER_LEAK_IN) == 0", source)
        self.assertIn("gpio_config_t config", source)
        self.assertIn("gpio_set_level(PIN_NIGHT_LIGHT_DRV, 0)", source)
        self.assertIn("inputs->quiet_hours && inputs->presence", rules)


if __name__ == "__main__":
    unittest.main()
