"""Configuration-driven model-role routing and deterministic permissions."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os
from typing import Any


@dataclass(frozen=True)
class Route:
    role: str
    provider: str
    mode: str
    model: str
    can_write_eda: bool
    requires_guards: bool = True
    base_url_env: str | None = None
    api_key_env: str | None = None


_FALLBACK_ROLES = {
    "requirement_agent": {"provider": "gpt", "mode": "reasoning", "can_write_eda": False, "requires_guards": True},
    "architecture_agent": {"provider": "gpt", "mode": "reasoning", "can_write_eda": False, "requires_guards": True},
    "datasheet_reviewer": {"provider": "gemini4", "mode": "long_context", "can_write_eda": False, "requires_guards": True},
    "pcb_visual_reviewer": {"provider": "gemini4", "mode": "vision", "can_write_eda": False, "requires_guards": True},
    "eda_agent": {"provider": "gpt", "mode": "tool_use", "can_write_eda": True, "requires_guards": True},
    "release_agent": {"provider": "gpt", "mode": "structured_output", "can_write_eda": False, "requires_guards": True},
}


def _scalar(value: str) -> Any:
    value = value.strip().strip('"\'')
    if value.lower() in {"true", "false"}:
        return value.lower() == "true"
    if value.lower() in {"null", "~"}:
        return None
    return value


def _load_yaml_subset(path: Path) -> dict[str, Any]:
    """Parse the small, dependency-free YAML subset used by model-routing.yaml."""
    result: dict[str, Any] = {"providers": {}, "roles": {}}
    section: str | None = None
    item: str | None = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip() or line.lstrip().startswith("-"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        content = line.strip()
        if indent == 2 and content.endswith(":"):
            section = content[:-1]
            item = None
            result.setdefault(section, {})
            continue
        if indent == 4 and content.endswith(":") and section in {"providers", "roles"}:
            item = content[:-1]
            result.setdefault(section, {})[item] = {}
            continue
        if indent >= 6 and ":" in content and section in {"providers", "roles"} and item:
            key, value = content.split(":", 1)
            result[section][item][key.strip()] = _scalar(value)
    return result


def _config_path() -> Path:
    configured = os.getenv("WISH2CARE_ROUTING_CONFIG")
    if configured:
        return Path(configured).expanduser().resolve()
    return Path(__file__).resolve().parents[1] / "config" / "model-routing.yaml"


def _routing_config() -> dict[str, Any]:
    path = _config_path()
    try:
        return _load_yaml_subset(path)
    except (OSError, ValueError):
        return {"providers": {}, "roles": _FALLBACK_ROLES}


def route_for(role: str) -> Route:
    config = _routing_config()
    role_config = config.get("roles", {}).get(role)
    if not isinstance(role_config, dict):
        role_config = _FALLBACK_ROLES.get(role)
    if not isinstance(role_config, dict):
        raise ValueError(f"Unknown agent role: {role}")
    provider_name = str(role_config.get("provider", ""))
    providers = config.get("providers", {})
    provider_config = providers.get(provider_name, {}) if isinstance(providers, dict) else {}
    if not isinstance(provider_config, dict):
        provider_config = {}
    default_model = str(provider_config.get("default_model", "gpt-4.1" if provider_name == "gpt" else "gemini-4"))
    model_env = str(provider_config.get("model_env", "WISH2CARE_GPT_MODEL" if provider_name == "gpt" else "WISH2CARE_GEMINI_MODEL"))
    base_url_env = provider_config.get("base_url_env")
    api_key_env = provider_config.get("api_key_env")
    return Route(
        role=role,
        provider=provider_name,
        mode=str(role_config.get("mode", "reasoning")),
        model=os.getenv(model_env, default_model),
        can_write_eda=bool(role_config.get("can_write_eda", False)),
        requires_guards=bool(role_config.get("requires_guards", True)),
        base_url_env=str(base_url_env) if base_url_env else None,
        api_key_env=str(api_key_env) if api_key_env else None,
    )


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
    """Create reproducibility metadata without credentials or raw input."""
    return {"role": route.role, "provider": route.provider, "model": route.model, "mode": route.mode, "task": task}
