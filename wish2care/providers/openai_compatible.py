from __future__ import annotations

import json
import os
from time import perf_counter
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from ..model_router import Route, route_for
from .base import ProviderRequest, ProviderResponse, RunRecorder


def _enabled() -> bool:
    return os.getenv("WISH2CARE_ENABLE_NETWORK_MODE", "0").lower() in {"1", "true", "yes", "on"}


class OpenAICompatibleProvider:
    """Small stdlib-only adapter for OpenAI-compatible chat endpoints.

    It is fail-closed by default. The endpoint and key are read only from
    environment variables; neither is written into run evidence.
    """

    def __init__(self, route: Route | None = None, *, role: str | None = None, base_url: str | None = None, api_key: str | None = None, model: str | None = None, timeout: float = 60.0, recorder: RunRecorder | None = None):
        self.route = route or route_for(role or "requirement_agent")
        self.base_url = (base_url or os.getenv(self.route.base_url_env or "WISH2CARE_OPENAI_BASE_URL", "")).rstrip("/")
        self.api_key = api_key or os.getenv(self.route.api_key_env or "WISH2CARE_OPENAI_API_KEY", "")
        self.model = model or self.route.model
        self.timeout = timeout
        self.recorder = recorder or RunRecorder()

    def _endpoint(self) -> str:
        if not self.base_url:
            raise RuntimeError("No OpenAI-compatible base URL configured")
        return self.base_url if self.base_url.endswith("/chat/completions") else self.base_url + "/chat/completions"

    def complete(self, request: ProviderRequest) -> ProviderResponse:
        if not _enabled():
            raise RuntimeError("Network mode is disabled; set WISH2CARE_ENABLE_NETWORK_MODE=1 for an explicit provider call")
        if not self.api_key:
            raise RuntimeError("No provider API key configured in the environment")
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "Return concise structured JSON when possible."},
                {"role": "user", "content": json.dumps({"task": request.task, "input": request.input}, ensure_ascii=False)},
            ],
            "temperature": 0,
        }
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        http_request = Request(self._endpoint(), data=body, method="POST", headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"})
        started = perf_counter()
        try:
            with urlopen(http_request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8")
            output = json.loads(raw)
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            elapsed_ms = round((perf_counter() - started) * 1000)
            self.recorder.record(provider=self.route.provider, model=self.model, role=request.role, task=request.task, input_value=request.input, elapsed_ms=elapsed_ms, output_summary=f"error:{type(exc).__name__}")
            raise RuntimeError(f"OpenAI-compatible provider request failed: {exc}") from exc
        elapsed_ms = round((perf_counter() - started) * 1000)
        choices = output.get("choices") if isinstance(output, dict) else None
        summary = "response received"
        if isinstance(choices, list) and choices:
            message = choices[0].get("message", {}) if isinstance(choices[0], dict) else {}
            summary = str(message.get("content", ""))[:1000]
        record = self.recorder.record(provider=self.route.provider, model=self.model, role=request.role, task=request.task, input_value=request.input, elapsed_ms=elapsed_ms, output_summary=summary)
        return ProviderResponse(model=self.model, output=output if isinstance(output, dict) else {"value": output}, run_record=record)
