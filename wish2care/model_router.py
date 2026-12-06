"""Model-role routing and permission checks.

This module only selects roles. It never makes a network call and never stores
credentials. Providers can be implemented later behind this contract.
"""
from __future__ import annotations

from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Route:
    role: str
    provider: str
    mode: str
    model: str
    can_write_eda: bool
    requires_guards: bool = True


_ROLE_DEFAULTS = {
    "requirement_agent": ("gpt", "reasoning", "gpt-4.1", False, True),
    "architecture_agent": ("gpt", "reasoning", "gpt-4.1", False, True),
    "datasheet_reviewer": ("gemini4", "long_context", "gemini-4", False, True),
    "pcb_visual_reviewer": ("gemini4", "vision", "gemini-4", False, True),
    "eda_agent": ("gpt", "tool_use", "gpt-4.1", True, True),
    "release_agent": ("gpt", "structured_output", "gpt-4.1", False, True),
}


def route_for(role: str) -> Route:
    try:
        provider, mode, default_model, can_write, guards = _ROLE_DEFAULTS[role]
    except KeyError as exc:
        raise ValueError(f"Unknown agent role: {role}") from exc
    env_name = "WISH2CARE_GPT_MODEL" if provider == "gpt" else "WISH2CARE_GEMINI_MODEL"
    return Route(role, provider, mode, os.getenv(env_name, default_model), can_write, guards)


def check_action(route: Route, action: str) -> None:
    """Reject actions that violate role boundaries before tool execution."""
    if action in {"write_eda", "modify_pcb", "export_manufacturing"}:
        if not route.can_write_eda:
            raise PermissionError(f"Role {route.role} may review but cannot perform {action}")
        if not route.requires_guards:
            raise PermissionError("EDA writes require deterministic guards")
    if action in {"actuate_gas_valve", "switch_mains", "unlock_door", "dispense_medication"}:
        raise PermissionError(f"High-risk action is blocked: {action}")


def run_record(route: Route, task: str) -> dict[str, str]:
    """Create a reproducibility record without including credentials or prompts."""
    return {"role": route.role, "provider": route.provider, "model": route.model, "mode": route.mode, "task": task}
