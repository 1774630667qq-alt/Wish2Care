import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from wish2care.providers.base import ProviderRequest, RunRecorder
from wish2care.providers.matrix import run_provider_matrix
from wish2care.providers.openai_compatible import OpenAICompatibleProvider


ROOT = Path(__file__).parents[1]


class ProviderTests(unittest.TestCase):
    def test_network_disabled_fails_before_transport(self):
        provider = OpenAICompatibleProvider(base_url="http://127.0.0.1:1", api_key="secret")
        request = ProviderRequest(role="requirement_agent", task="smoke", input={})
        with patch("wish2care.providers.openai_compatible.urlopen") as transport:
            with self.assertRaisesRegex(RuntimeError, "Network mode is disabled"):
                provider.complete(request)
        transport.assert_not_called()

    def test_recorder_redacts_credentials(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "runs.jsonl"
            recorder = RunRecorder(path)
            recorder.record(provider="test", model="test", role="test", task="smoke", input_value={"api_key": "SECRET_KEY", "value": "ok"}, elapsed_ms=1, output_summary="Bearer SECRET_KEY api_key=SECRET_KEY")
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("SECRET_KEY", text)
            self.assertIn("<redacted>", text)

    def test_provider_matrix_is_disabled_without_network(self):
        old = os.environ.pop("WISH2CARE_ENABLE_NETWORK_MODE", None)
        try:
            result = run_provider_matrix(ROOT / "config/provider-matrix.json", ROOT / "tests/cases/provider_smoke.json")
        finally:
            if old is not None:
                os.environ["WISH2CARE_ENABLE_NETWORK_MODE"] = old
        self.assertGreaterEqual(result["provider_count"], 10)
        self.assertTrue(all(item["status"] == "disabled" for item in result["results"]))


if __name__ == "__main__":
    unittest.main()
