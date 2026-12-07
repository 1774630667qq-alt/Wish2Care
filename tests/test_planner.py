import json
import unittest
from pathlib import Path

from wish2care.planner import plan_wish


ROOT = Path(__file__).parent


def load_case(name):
    return json.loads((ROOT / "cases" / name).read_text(encoding="utf-8"))


class PlannerTests(unittest.TestCase):
    def test_night_care_plan_is_reviewable(self):
        plan = plan_wish(load_case("night_care.json"))
        self.assertEqual(plan["validation"]["status"], "ready_for_review")
        self.assertLessEqual(plan["estimated_cost_rmb"], 800)
        self.assertEqual(plan["locked_constraints"]["board_outline"], "60x40mm")
        self.assertTrue(any(w["name"] == "night_departure_light" for w in plan["workflows"]))

    def test_incremental_case_keeps_locked_constraints_and_reports_diff(self):
        plan = plan_wish(load_case("add_water_sensor.json"))
        self.assertEqual(plan["locked_constraints"], {"board_outline": "60x40mm", "logic_voltage": "3.3V"})
        self.assertTrue(any(item["id"] == "water_leak" for item in plan["components"]))
        self.assertEqual(plan["revision"]["revision_of"], "night_care")
        self.assertEqual(plan["revision"]["diff"]["added"], ["water_leak"])

    def test_incremental_case_blocks_locked_constraint_tampering(self):
        wish = load_case("add_water_sensor.json")
        wish["locked"]["board_outline"] = "80x40mm"
        plan = plan_wish(wish)
        self.assertEqual(plan["validation"]["status"], "blocked")
        codes = {item["code"] for item in plan["validation"]["issues"]}
        self.assertIn("locked_constraint_changed", codes)
        self.assertEqual(plan["locked_constraints"]["board_outline"], "60x40mm")

    def test_high_risk_actions_are_blocked(self):
        plan = plan_wish(load_case("high_risk_request.json"))
        self.assertEqual(plan["validation"]["status"], "blocked")
        codes = {item["code"] for item in plan["validation"]["issues"]}
        self.assertIn("unsafe_actuator", codes)


if __name__ == "__main__":
    unittest.main()
