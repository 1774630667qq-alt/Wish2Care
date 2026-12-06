from __future__ import annotations

from ..model_router import check_action, route_for, run_record
from .base import ProviderRequest, ProviderResponse
from .openai_compatible import OpenAICompatibleProvider


class Gemini4Provider:
    """Gemini review-role wrapper using a compatible gateway when configured."""

    def __init__(self, model: str | None = None):
        self.route = route_for("datasheet_reviewer")
        self.transport = OpenAICompatibleProvider(route=self.route, model=model)

    def complete(self, request: ProviderRequest) -> ProviderResponse:
        return self.transport.complete(request)

    def authorize_eda_write(self) -> None:
        check_action(self.route, "write_eda")

    def record(self, task: str) -> dict[str, str]:
        return run_record(self.route, task)
