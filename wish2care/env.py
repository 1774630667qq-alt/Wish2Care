"""Small standard-library .env loader for local, ignored credentials."""
from __future__ import annotations

import os
from pathlib import Path


def _parse_line(line: str) -> tuple[str, str] | None:
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or "=" not in stripped:
        return None
    key, value = stripped.split("=", 1)
    key = key.strip()
    value = value.strip()
    if not key or any(char.isspace() for char in key):
        return None
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        value = value[1:-1]
    return key, value


def load_local_env(root: str | Path | None = None) -> list[str]:
    """Load ignored local files without overriding process environment values."""
    base = Path(root or Path.cwd()).resolve()
    loaded: list[str] = []
    for name in (".env", ".env.local"):
        path = base / name
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            item = _parse_line(line)
            if item is None:
                continue
            key, value = item
            if key not in os.environ:
                os.environ[key] = value
        loaded.append(str(path))
    return loaded

