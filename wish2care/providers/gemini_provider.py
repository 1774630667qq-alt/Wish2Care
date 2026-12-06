from __future__ import annotations

import os
from ..model_router import route_for, check_action, run_record
from .base import ProviderRequest, ProviderResponse


class Gemini4Provider:
    """Placeholder for Gemini 4 document and visual review adapter."""

    def __init__(self, model: str | None = None):
        self.route = route_for("datasheet_reviewer")
        if model:
            self.route = self.route.__class__(self.route.role, self.route.provider, self.route.mode, model, self.route.can_write_eda, self.route.requires_guards)

    def complete(self, request: ProviderRequest) -> ProviderResponse:
        if not os.getenv("WISH2CARE_ENABLE_NETWORK_MODE"):
            raise RuntimeError("Gemini provider is scaffold-only; network mode is disabled")
        raise NotImplementedError("Implement the approved Gemini adapter and retain review evidence")

    def authorize_eda_write(self) -> None:
        check_action(self.route, "write_eda")

    def record(self, task: str) -> dict[str, str]:
        return run_record(self.route, task)
