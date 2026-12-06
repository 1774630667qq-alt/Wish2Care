from __future__ import annotations

from dataclasses import dataclass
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
    run_record: dict[str, str]


class ModelProvider(Protocol):
    def complete(self, request: ProviderRequest) -> ProviderResponse:
        ...
