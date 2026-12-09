from __future__ import annotations
import os
from pathlib import Path
import subprocess
from typing import Any
from wish2care.toolchain import toolchain_root


def run_freerouting(dsn: str | Path, *, output_ses: str | Path | None = None, jar: str | Path | None = None, timeout: int = 120) -> dict[str, Any]:
    root = toolchain_root(ci=os.environ.get("CI") == "true")
    dsn = Path(dsn)
    ses = Path(output_ses) if output_ses else dsn.with_suffix(".ses")
    native = root / "freerouting" / "freerouting-cli.exe"
    jar_path = Path(jar) if jar else root / "freerouting" / "freerouting-cli.jar"
    ses.parent.mkdir(parents=True, exist_ok=True)
    if jar_path.is_file():
        command = ["java", "-Djava.awt.headless=true", f"-Djava.io.tmpdir={root / 'tmp'}", "-jar", str(jar_path), "-de", str(dsn), "-do", str(ses)]
    elif native.is_file():
        command = [str(native), "-de", str(dsn), "-do", str(ses)]
    else:
        command = [str(native), "-de", str(dsn), "-do", str(ses)]
    try:
        proc = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "returncode": None, "stdout": "", "stderr": str(exc), "command": command, "ses": str(ses)}
    return {"ok": proc.returncode == 0 and ses.is_file(), "returncode": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr, "command": command, "ses": str(ses)}
