from __future__ import annotations

import os
from ..model_router import route_for, check_action, run_record
from .base import ProviderRequest, ProviderResponse


class GPTProvider:
    """Placeholder for the future GPT API/host adapter.

    It deliberately fails closed until an explicit provider implementation is added.
    """

    def __init__(self, model: str | None = None):
        self.route = route_for("eda_agent")
        if model:
            self.route = self.route.__class__(self.route.role, self.route.provider, self.route.mode, model, self.route.can_write_eda, self.route.requires_guards)

    def complete(self, request: ProviderRequest) -> ProviderResponse:
        if not os.getenv("WISH2CARE_ENABLE_NETWORK_MODE"):
            raise RuntimeError("GPT provider is scaffold-only; network mode is disabled")
        raise NotImplementedError("Implement the approved GPT adapter and audit its tool calls")

    def authorize_eda_write(self) -> None:
        check_action(self.route, "write_eda")

    def record(self, task: str) -> dict[str, str]:
        return run_record(self.route, task)
