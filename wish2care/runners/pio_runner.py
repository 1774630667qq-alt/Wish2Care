from __future__ import annotations
import os
from pathlib import Path
import subprocess
from typing import Any
from ..toolchain import toolchain_root


def run_platformio(project_dir: str | Path, *, environment: str | None = None, extra_args: list[str] | None = None, timeout: int = 600) -> dict[str, Any]:
    root = toolchain_root(ci=os.environ.get("CI") == "true")
    env = os.environ.copy()
    env["PLATFORMIO_CORE_DIR"] = str(root / "platformio")
    pio_candidates = [root / "venv" / "Scripts" / "pio.exe", root / "venv" / "bin" / "pio"]
    pio = next((candidate for candidate in pio_candidates if candidate.is_file()), Path("pio"))
    command = [str(pio), "run", "--project-dir", str(Path(project_dir))]
    if environment:
        command.extend(["-e", environment])
    command.extend(extra_args or [])
    try:
        proc = subprocess.run(command, capture_output=True, text=True, timeout=timeout, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "returncode": None, "stdout": "", "stderr": str(exc), "command": command, "platformio_core_dir": env["PLATFORMIO_CORE_DIR"]}
    return {"ok": proc.returncode == 0, "returncode": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr, "command": command, "platformio_core_dir": env["PLATFORMIO_CORE_DIR"]}
