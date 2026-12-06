"""Run one deterministic smoke input across configured OpenAI-compatible slots."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from ..model_router import Route
from .base import ProviderRequest, RunRecorder
from .openai_compatible import OpenAICompatibleProvider


def _network_enabled() -> bool:
    return os.getenv("WISH2CARE_ENABLE_NETWORK_MODE", "0").lower() in {"1", "true", "yes", "on"}


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def run_provider_matrix(config_path: str | Path, input_path: str | Path, *, output_path: str | Path | None = None) -> dict[str, Any]:
    """Evaluate every configured vendor slot with the same input.

    Network access is deliberately represented as ``disabled`` when the
    explicit opt-in is absent. This makes a local matrix run useful without
    attempting any external request.
    """
    config = _load_json(Path(config_path))
    sample = _load_json(Path(input_path))
    entries = config.get("providers", [])
    if not isinstance(entries, list):
        raise ValueError("provider matrix must contain a providers list")
    enabled = _network_enabled()
    results: list[dict[str, Any]] = []
    recorder = RunRecorder()
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        provider_id = str(entry.get("id", "unknown"))
        model_env = str(entry.get("model_env", ""))
        base_url_env = str(entry.get("base_url_env", ""))
        api_key_env = str(entry.get("api_key_env", ""))
        model = os.getenv(model_env, str(entry.get("default_model", provider_id)))
        item: dict[str, Any] = {"id": provider_id, "name": entry.get("name", provider_id), "model": model}
        if not enabled:
            item.update({"status": "disabled", "reason": "WISH2CARE_ENABLE_NETWORK_MODE is not enabled"})
            results.append(item)
            continue
        base_url = os.getenv(base_url_env, "") if base_url_env else ""
        api_key = os.getenv(api_key_env, "") if api_key_env else ""
        if not base_url or not api_key:
            missing = [name for name, value in ((base_url_env, base_url), (api_key_env, api_key)) if name and not value]
            item.update({"status": "blocked", "reason": "missing provider environment: " + ", ".join(missing)})
            results.append(item)
            continue
        route = Route(role="provider_matrix", provider=provider_id, mode="smoke", model=model, can_write_eda=False, requires_guards=True, base_url_env=base_url_env, api_key_env=api_key_env)
        provider = OpenAICompatibleProvider(route=route, recorder=recorder)
        request = ProviderRequest(role="provider_matrix", task=str(sample.get("task", "provider_smoke")), input=dict(sample.get("input", {})))
        try:
            response = provider.complete(request)
        except RuntimeError as exc:
            item.update({"status": "error", "reason": str(exc)})
        else:
            item.update({"status": "pass", "run_record": response.run_record})
        results.append(item)
    result = {"schema": "wish2care.provider-matrix/v1", "network_enabled": enabled, "input": sample, "provider_count": len(results), "results": results}
    if output_path:
        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result
