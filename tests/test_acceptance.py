import unittest
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


class AcceptanceTests(unittest.TestCase):
    def test_explicit_weights_sum_to_100_and_completion_clears_gate(self):
        document = yaml.safe_load((ROOT / "acceptance.yaml").read_text(encoding="utf-8"))
        checks = document["checks"]
        self.assertTrue(checks)
        self.assertEqual(sum(item["weight"] for item in checks), 100)
        for item in checks:
            self.assertGreaterEqual(item["completion"], 0)
            self.assertLessEqual(item["completion"], 100)
        weighted = sum(item["weight"] * item["completion"] for item in checks) / 100
        self.assertEqual(document["summary"]["weighted_completion_percent"], weighted)
        self.assertGreaterEqual(weighted, 80)


if __name__ == "__main__":
    unittest.main()
