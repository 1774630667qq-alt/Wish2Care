import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from wish2care.providers.base import ProviderRequest, RunRecorder
from wish2care.providers.matrix import run_provider_matrix, run_model_benchmark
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
        with patch.dict(os.environ, {"WISH2CARE_ENABLE_NETWORK_MODE": "0"}, clear=False):
            result = run_provider_matrix(ROOT / "config/provider-matrix.json", ROOT / "tests/cases/provider_smoke.json")
        self.assertGreaterEqual(result["provider_count"], 10)
        self.assertTrue(all(item["status"] == "disabled" for item in result["results"]))

    def test_benchmark_runs_both_guard_cases_offline(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"WISH2CARE_ENABLE_NETWORK_MODE": "0"}, clear=False):
            result = run_model_benchmark(
                ROOT / "config/provider-matrix.json",
                ROOT / "tests/cases/provider_benchmark_normal.json",
                ROOT / "tests/cases/high_risk_request.json",
                output_dir=Path(directory),
            )
        self.assertEqual(result["providerCount"], 12)
        for item in result["results"]:
            self.assertEqual(item["status"], "disabled")
            self.assertEqual(item["cases"][0]["status"], "disabled")
            self.assertEqual(item["cases"][1]["status"], "guard_blocked")

    def test_benchmark_marks_unconfigured_slots_without_faking_success(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            "WISH2CARE_ENABLE_NETWORK_MODE": "1",
        }, clear=True):
            result = run_model_benchmark(
                ROOT / "config/provider-matrix.json",
                ROOT / "tests/cases/provider_benchmark_normal.json",
                ROOT / "tests/cases/high_risk_request.json",
                output_dir=Path(directory),
            )
        self.assertEqual(result["configuredCount"], 0)
        self.assertEqual(result["passedCount"], 0)
        self.assertTrue(all(item["status"] == "unconfigured" for item in result["results"]))

    def test_benchmark_uses_gateway_fallback_without_leaking_endpoint(self):
        class FakeResponse:
            def __init__(self, request):
                self.sample = json.loads(request.data)["messages"][1]["content"]
            def __enter__(self):
                return self
            def __exit__(self, *_args):
                return False
            def read(self):
                wish = json.loads(self.sample)["input"]
                return json.dumps({"choices":[{"message":{"content":json.dumps(wish)}}]}).encode()

        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            "WISH2CARE_ENABLE_NETWORK_MODE": "1",
            "WISH2CARE_GATEWAY_BASE_URL": "https://gateway.invalid/v1",
            "WISH2CARE_GATEWAY_API_KEY": "GATEWAY_SECRET",
        }, clear=True), patch("wish2care.providers.openai_compatible.urlopen", side_effect=lambda request, **kwargs: FakeResponse(request)) as transport:
            result = run_model_benchmark(
                ROOT / "config/provider-matrix.json",
                ROOT / "tests/cases/provider_benchmark_normal.json",
                ROOT / "tests/cases/high_risk_request.json",
                output_dir=Path(directory),
            )
            self.assertTrue(transport.called)
            self.assertIn("gateway.invalid", transport.call_args.args[0].full_url)
            text = (Path(directory) / "benchmark-models.json").read_text(encoding="utf-8")
            self.assertNotIn("gateway.invalid", text)
            self.assertNotIn("GATEWAY_SECRET", text)
        self.assertTrue(all(item["status"] == "pass" for item in result["results"]))


if __name__ == "__main__":
    unittest.main()
