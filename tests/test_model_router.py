import os
import unittest

from wish2care.model_router import check_action, route_for, run_record


class ModelRouterTests(unittest.TestCase):
    def test_role_routing_defaults(self):
        eda = route_for("eda_agent")
        visual = route_for("pcb_visual_reviewer")
        self.assertEqual(eda.provider, "gpt")
        self.assertTrue(eda.can_write_eda)
        self.assertEqual(visual.provider, "gemini4")
        self.assertFalse(visual.can_write_eda)

    def test_route_reads_yaml_and_environment_override(self):
        old = os.environ.get("WISH2CARE_GPT_MODEL")
        try:
            os.environ["WISH2CARE_GPT_MODEL"] = "test-model-from-env"
            self.assertEqual(route_for("eda_agent").model, "test-model-from-env")
        finally:
            if old is None:
                os.environ.pop("WISH2CARE_GPT_MODEL", None)
            else:
                os.environ["WISH2CARE_GPT_MODEL"] = old

    def test_visual_reviewer_cannot_write_eda(self):
        with self.assertRaises(PermissionError):
            check_action(route_for("pcb_visual_reviewer"), "write_eda")

    def test_high_risk_action_is_always_blocked(self):
        with self.assertRaises(PermissionError):
            check_action(route_for("eda_agent"), "actuate_gas_valve")

    def test_run_record_is_safe_metadata(self):
        record = run_record(route_for("datasheet_reviewer"), "review connector datasheet")
        self.assertEqual(record["provider"], "gemini4")
        self.assertNotIn("api_key", record)


if __name__ == "__main__":
    unittest.main()
