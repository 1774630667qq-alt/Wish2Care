from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import os
import re
import sys
from typing import Any, Protocol


@dataclass
class ProviderRequest:
    role: str
    task: str
    input: dict[str, Any]


@dataclass
class ProviderResponse:
    model: str
    output: dict[str, Any]
    run_record: dict[str, Any]


class ModelProvider(Protocol):
    def complete(self, request: ProviderRequest) -> ProviderResponse:
        ...


_SECRET_PATTERN = re.compile(r"(?i)(bearer\s+|(?:api[_-]?key|access[_-]?token|refresh[_-]?token|password|secret)\s*[:=]\s*)([^\s,;\"'}]+)")


def redact_text(value: str, limit: int = 1000) -> str:
    """Bound text and remove common credential forms before evidence storage."""
    return _SECRET_PATTERN.sub(lambda match: f"{match.group(1)}<redacted>", value)[:limit]


def safe_input_sample(value: Any, limit: int = 500) -> str:
    """Return a bounded structural sample without credentials or raw secrets."""
    if isinstance(value, dict):
        value = {str(k): "<redacted>" if any(token in str(k).lower() for token in ("key", "token", "secret", "password")) else type(v).__name__ for k, v in value.items()}
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    return redact_text(text, limit)


class RunRecorder:
    """Append JSONL run metadata to a caller-selected local evidence path."""

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path or os.getenv("WISH2CARE_RUN_LOG", "artifacts/generated/model_runs.jsonl"))

    def append(self, record: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")

    def record(self, *, provider: str, model: str, role: str, task: str, input_value: Any, elapsed_ms: int, output_summary: str, command: str | None = None) -> dict[str, Any]:
        record = {
            "schema": "wish2care.model-run/v1",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "provider": provider,
            "model": model,
            "role": role,
            "task": task,
            "input_sample": safe_input_sample(input_value),
            "command": command or " ".join(sys.argv),
            "elapsed_ms": int(elapsed_ms),
            "output_summary": redact_text(output_summary),
        }
        self.append(record)
        return record
