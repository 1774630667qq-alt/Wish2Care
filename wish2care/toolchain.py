"""Deterministic, non-C-drive external toolchain discovery.

The project never installs tools as an import side effect. This module only
discovers versions and creates the approved cache directories. On Windows the
default root is ``D:\\Wish2Care_Toolchains`` (or E: when D: is unavailable).
"""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
from typing import Any


def toolchain_root(ci: bool = False) -> Path:
    configured = os.environ.get("WISH2CARE_TOOLCHAIN_ROOT")
    if configured:
        root = Path(configured)
    elif ci or os.name != "nt":
        root = Path(os.environ.get("WISH2CARE_CI_TOOLCHAIN_ROOT", ".cache/wish2care-toolchains"))
    else:
        root = Path("D:/Wish2Care_Toolchains") if Path("D:/").exists() else Path("E:/Wish2Care_Toolchains")
    if os.name == "nt" and not ci:
        assert_non_c_drive(root)
    return root


def assert_non_c_drive(path: str | Path) -> Path:
    resolved = Path(path).expanduser().resolve()
    if os.name == "nt" and resolved.drive.upper() == "C:":
        raise RuntimeError(f"external toolchain path must not be on C: drive: {resolved}")
    return resolved


def ensure_layout(root: str | Path | None = None, *, ci: bool = False) -> dict[str, str]:
    base = toolchain_root(ci) if root is None else Path(root)
    if os.name == "nt" and not ci:
        assert_non_c_drive(base)
    names = ("venv", "pip-cache", "platformio", "ngspice", "freerouting", "downloads", "tmp")
    result = {name: str(base / name) for name in names}
    for value in result.values():
        Path(value).mkdir(parents=True, exist_ok=True)
    return result


def _command_version(command: str, args: tuple[str, ...] = ("--version",)) -> dict[str, Any]:
    path = str(command) if Path(command).is_file() else shutil.which(command)
    if not path:
        return {"found": False, "command": command, "path": None, "version": None}
    try:
        proc = subprocess.run([path, *args], capture_output=True, text=True, timeout=8)
        text = (proc.stdout or proc.stderr).strip()
        match = re.search(r"\d+(?:\.\d+)+(?:[-+][\w.]+)?", text)
        return {"found": proc.returncode == 0, "command": command, "path": path, "version": match.group(0) if match else text[:120]}
    except (OSError, subprocess.SubprocessError) as exc:
        return {"found": False, "command": command, "path": path, "version": None, "error": str(exc)}


def _python_modules() -> dict[str, Any]:
    modules = {}
    for name in ("z3", "shapely", "networkx", "scipy", "yaml", "pytest"):
        spec = importlib.util.find_spec(name)
        modules[name] = {"found": spec is not None, "origin": getattr(spec, "origin", None) if spec else None}
    return modules


def doctor(*, ci: bool = False, strict: bool = False, root: str | Path | None = None) -> dict[str, Any]:
    paths = ensure_layout(root, ci=ci)
    commands = {
        "gcc": _command_version("gcc"),
        "java": _command_version("java"),
        "ngspice": _command_version("ngspice_con.exe" if os.name == "nt" else "ngspice"),
    }
    if os.name == "nt":
        candidates = [Path(paths["ngspice"]) / "ngspice_con.exe", *Path(paths["ngspice"]).rglob("ngspice_con.exe")]
        candidate = next((item for item in candidates if item.is_file()), None)
        if candidate:
            commands["ngspice"] = _command_version(str(candidate))
    freerouting = Path(paths["freerouting"]) / "freerouting-cli.exe"
    freerouting_jar = Path(paths["freerouting"]) / "freerouting-cli.jar"
    pio_root = Path(paths["platformio"])
    lceda = Path("E:/lceda-pro/lceda-pro.exe")
    elib = Path("E:/lceda-pro/resources/app/assets/db/lceda-std.elib")
    modules = _python_modules()
    # PlatformIO stores its package cache below PLATFORMIO_CORE_DIR.  The
    # report exposes the resolved location so CI and local runs can assert
    # that no implicit C:\Users\...\.platformio cache was created.
    platformio_import = importlib.util.find_spec("platformio") is not None
    expected_modules = ("z3", "shapely", "networkx", "scipy", "yaml", "pytest")
    python_deps_ok = all(modules[name]["found"] for name in expected_modules)
    report: dict[str, Any] = {
        "schema": "wish2care.toolchain-doctor/v1",
        "platform": platform.platform(),
        "root": str(toolchain_root(ci) if root is None else Path(root)),
        "paths": paths,
        "non_c_drive_verified": ci or os.name != "nt" or Path(paths["tmp"]).drive.upper() != "C:",
        "python": modules,
        "commands": commands,
        "freerouting": {"found": freerouting.is_file() or freerouting_jar.is_file(), "path": str(freerouting if freerouting.is_file() else freerouting_jar), "native": freerouting.is_file(), "jar": freerouting_jar.is_file()},
        "platformio": {"found": platformio_import, "core_dir": str(pio_root), "core_dir_on_c_drive": pio_root.drive.upper() == "C:"},
        "c_drive_platformio_exists": pio_root.drive.upper() == "C:",
        "lceda": {"found": lceda.is_file(), "path": str(lceda), "elib_found": elib.is_file(), "status": "skipped_on_ci" if ci else "probed"},
    }
    # CI intentionally skips GUI-only lceda and FreeRouting.  Native ngspice
    # is still required there because the CI job installs it explicitly.
    native_ok = all(item.get("found") for item in commands.values())
    external_ok = ci or (freerouting.is_file() and lceda.is_file() and elib.is_file())
    report["checks"] = {"python_dependencies": python_deps_ok, "native_commands": native_ok, "external_artifacts": external_ok}
    report["ok"] = python_deps_ok and native_ok and report["non_c_drive_verified"] and (ci or external_ok)
    if strict and not report["ok"]:
        report["strict_failure"] = True
    return report


def write_doctor(path: str | Path, **kwargs: Any) -> dict[str, Any]:
    report = doctor(**kwargs)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report
