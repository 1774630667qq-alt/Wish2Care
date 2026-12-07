import json
import math
import unittest
from pathlib import Path

from wish2care.synthesizer import (
    GPIO_FLASH,
    GPIO_INPUT_ONLY,
    GPIO_STRAPPING,
    SynthesisError,
    synthesize_wish,
)


ROOT = Path(__file__).parent


def load_case(name: str) -> dict:
    return json.loads((ROOT / "cases" / name).read_text(encoding="utf-8"))


class SynthesizerTests(unittest.TestCase):
    def test_night_case_has_conflict_free_safe_pin_map(self):
        design = synthesize_wish(load_case("night_care.json"))
        pins = design.pin_map
        self.assertEqual(len(pins), len(set(pins.values())))
        self.assertTrue(set(pins.values()).isdisjoint(GPIO_FLASH))
        self.assertTrue(set(pins.values()).isdisjoint(GPIO_STRAPPING))
        for name, gpio in pins.items():
            if name.endswith("_DRV") or name == "I2C_SCL" or name == "MMWAVE_TX":
                self.assertNotIn(gpio, GPIO_INPUT_ONLY)
        self.assertIn("nmos_2n7002", {item.catalog_id for item in design.board_spec.pcb_components})
        self.assertIn("diode_1n4148w", {item.catalog_id for item in design.board_spec.pcb_components})
        self.assertIn("res_10k_basic", {item.catalog_id for item in design.board_spec.pcb_components})
        self.assertEqual(design.board_spec.board_width_mm, 60.0)
        self.assertEqual(design.board_spec.board_height_mm, 40.0)

    def test_incremental_revision_preserves_locked_geometry_and_pins(self):
        baseline = synthesize_wish(load_case("night_care.json"))
        current = synthesize_wish(load_case("door_and_panic_care.json"), revision_of=baseline)
        self.assertEqual(current.board_spec.locked_snapshot()["board"], baseline.board_spec.locked_snapshot()["board"])
        for ref, coords in baseline.board_spec.locked_snapshot()["components"].items():
            self.assertEqual(current.board_spec.locked_snapshot()["components"][ref], coords)
        for name, gpio in baseline.pin_map.items():
            self.assertEqual(current.pin_map[name], gpio)

    def test_high_risk_wish_is_rejected_before_synthesis(self):
        with self.assertRaises(SynthesisError):
            synthesize_wish(load_case("high_risk_request.json"))

    def test_driver_subcircuits_have_gate_and_flyback_parts(self):
        design = synthesize_wish(load_case("night_care.json"))
        refs = {item.ref: item.catalog_id for item in design.board_spec.pcb_components}
        self.assertEqual(refs["Q1"], "nmos_2n7002")
        self.assertEqual(refs["D2"], "diode_1n4148w")
        self.assertEqual(refs["Q2"], "nmos_2n7002")
        self.assertEqual(refs["D3"], "diode_1n4148w")
        self.assertEqual(refs["R6"], "res_10k_basic")
        self.assertEqual(refs["R7"], "res_10k_basic")

    def test_case3_door_filter_clears_status_led_corridor(self):
        design = synthesize_wish(load_case("door_and_panic_care.json"))
        components = {item.ref: item for item in design.board_spec.schematic_components}
        c6 = components["C6"]
        d1 = components["D1"]
        self.assertLess(c6.body_bbox.bottom, d1.body_bbox.top)

    def test_case2_water_island_clears_mmwave_corridor(self):
        design = synthesize_wish(load_case("add_water_sensor.json"))
        components = {item.ref: item for item in design.board_spec.pcb_components}
        mmwave_start = (components["J2"].x_mm, components["J2"].y_mm)
        mmwave_end = (components["U1"].x_mm, components["U1"].y_mm)

        def distance_to_segment(point, start, end):
            dx = end[0] - start[0]
            dy = end[1] - start[1]
            length_sq = dx * dx + dy * dy
            t = ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / length_sq
            t = max(0.0, min(1.0, t))
            nearest = (start[0] + t * dx, start[1] + t * dy)
            return math.dist(point, nearest)

        for ref in ("J3", "R3", "C5"):
            point = (components[ref].x_mm, components[ref].y_mm)
            self.assertGreaterEqual(distance_to_segment(point, mmwave_start, mmwave_end), 5.0, ref)


if __name__ == "__main__":
    unittest.main()
