from __future__ import annotations
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any
from ..toolchain import toolchain_root


def run_ngspice_batch(netlist: str | Path, *, output_dir: str | Path | None = None, executable: str | None = None, timeout: int = 30) -> dict[str, Any]:
    """Run ngspice in batch mode and return stdout/stderr without GUI use."""
    root = toolchain_root(ci=os.environ.get("CI") == "true")
    temp_root = Path(output_dir) if output_dir else root / "tmp"
    temp_root.mkdir(parents=True, exist_ok=True)
    source = Path(netlist) if isinstance(netlist, (str, Path)) and "\n" not in str(netlist) and len(str(netlist)) < 240 else None
    if source is not None and source.is_file():
        path = source
    else:
        fd, name = tempfile.mkstemp(prefix="wish2care-", suffix=".cir", dir=temp_root)
        os.close(fd)
        path = Path(name)
        path.write_text(str(netlist), encoding="utf-8")
    if executable:
        exe = executable
    elif os.name == "nt":
        candidates = [root / "ngspice" / "ngspice_con.exe", *Path(root / "ngspice").rglob("ngspice_con.exe")]
        exe = str(next((item for item in candidates if item.is_file()), Path("ngspice_con.exe")))
    else:
        exe = "ngspice"
    try:
        proc = subprocess.run([exe, "-b", str(path)], capture_output=True, text=True, timeout=timeout, cwd=temp_root)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "returncode": None, "stdout": "", "stderr": str(exc), "netlist": str(path)}
    return {"ok": proc.returncode == 0, "returncode": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr, "netlist": str(path)}
