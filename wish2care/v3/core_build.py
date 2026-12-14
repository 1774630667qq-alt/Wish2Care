"""Compile and run the v3 production node and its GPIO-level qualification with GCC."""
from __future__ import annotations

from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any

from wish2care.toolchain import assert_non_c_drive, toolchain_root

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / "firmware" / "v3_core"
BOARDS = ROOT / "firmware" / "care_mesh_pro"


def core_qualification() -> dict[str, Any]:
    """Build outside the checkout, returning the actual per-scenario outcomes."""
    gcc = shutil.which("gcc")
    report: dict[str, Any] = {"ok": False, "compiler": gcc, "scenarios": []}
    if not gcc:
        return {**report, "error": "gcc not found"}
    base = assert_non_c_drive(toolchain_root() / "tmp") if os.name == "nt" else Path(tempfile.gettempdir())
    base.mkdir(parents=True, exist_ok=True)
    sources = [CORE / "care_v3.c", *sorted((CORE / "qualification").glob("*.c"))]
    inputs = [*sources, CORE / "care_v3.h", *sorted(BOARDS.glob("*/src/board_pins.h"))]
    report["sha256"] = {
        path.relative_to(ROOT).as_posix(): sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        for path in inputs
    }
    flags = ["-std=c99", "-Wall", "-Wextra", "-Werror", "-pedantic"]
    with tempfile.TemporaryDirectory(prefix="v3-core-", dir=base) as work:
        env = dict(os.environ, TEMP=work, TMP=work, TMPDIR=work)
        exe = Path(work) / ("qualification.exe" if os.name == "nt" else "qualification")
        command = [gcc, *flags, "-I", CORE, "-I", BOARDS, *sources, "-lm", "-o", exe]
        report["command"] = [str(item).replace(work, "<build>") for item in command]
        try:
            version = subprocess.run([gcc, "-dumpfullversion"], check=True, cwd=work, env=env,
                                     capture_output=True, text=True, timeout=5)
            report["gcc_version"] = version.stdout.strip()
            build = subprocess.run(command, cwd=work, env=env, capture_output=True, timeout=30)
            report["compile_returncode"] = build.returncode
            if build.returncode or build.stderr:
                return {**report, "error": (build.stderr or build.stdout).decode(errors="replace")[-3000:]}
            run = subprocess.run([exe], cwd=work, env=env, capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError) as exc:
            return {**report, "error": str(exc)}
        report["runtime_returncode"] = run.returncode
        for line in run.stdout.decode(errors="replace").splitlines():
            name, _, outcome = line.partition(" ")
            report["scenarios"].append({"name": name, "ok": outcome == "1"})
        cases = report["scenarios"]
        report["ok"] = (run.returncode == 0 and len({case["name"] for case in cases}) >= 8
                        and all(case["ok"] for case in cases))
        if not report["ok"]:
            report["error"] = run.stderr.decode(errors="replace")[-3000:]
    return report
