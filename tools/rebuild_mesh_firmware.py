"""Build all three ESP32 images offline and bind the outputs to LF-normalized inputs."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FIRMWARE = ROOT / "firmware/care_mesh_pro"
ROLES = ("carecore_hub", "caresentinel_wet", "carepager_mate")


def inputs():
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(
        p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        for p in sorted(FIRMWARE.rglob("*")) if p.suffix in {".c", ".h", ".cpp", ".ini"}}


def build(build_dir: Path, output: Path) -> None:
    base = Path(os.environ.get("WISH2CARE_TOOLCHAIN_ROOT", "D:/Wish2Care_Toolchains")).resolve()
    build_dir = build_dir.resolve()
    core = (base / "platformio").resolve()
    if base.drive.upper() == "C:" or not core.is_relative_to(base) or not build_dir.is_relative_to(base / "tmp"):
        raise ValueError("use non-system toolchain storage and a build directory under its tmp/")
    cache = build_dir.parent / "pio-workspace"
    cache.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PLATFORMIO_BUILD_DIR=str(build_dir), PLATFORMIO_CORE_DIR=str(core),
               PLATFORMIO_WORKSPACE_DIR=str(cache), TEMP=str(cache), TMP=str(cache),
               PIP_CACHE_DIR=str(base / "pip-cache"), PYTHONDONTWRITEBYTECODE="1",
               PLATFORMIO_SETTING_ENABLE_TELEMETRY="no", PLATFORMIO_SETTING_CHECK_PLATFORMIO_INTERVAL="0")
    command = ["-B", "-m", "platformio", "run", "-d", "firmware/care_mesh_pro", "-j", "3"]
    before = inputs()
    result = subprocess.run([sys.executable, *command], cwd=ROOT, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=1200)
    log = result.stdout
    (cache / "build.log").write_bytes(log)
    warnings = re.findall(rb"(?im)\bwarning\b", log)
    if result.returncode or warnings or inputs() != before:
        raise RuntimeError(f"build failed, changed inputs or {len(warnings)} warning(s) in {cache / 'build.log'}")
    outputs = []
    for board in ROLES:
        if not re.search(rb"(?mi)^" + board.encode("ascii") + rb"\s+SUCCESS\b", log):
            raise ValueError(f"missing PlatformIO success summary for {board}")
        for fmt, magic in (("elf", b"\x7fELF"), ("bin", b"\xe9")):
            binary = (build_dir / board / f"firmware.{fmt}").read_bytes()
            if not binary.startswith(magic):
                raise ValueError(f"invalid firmware for {board}: {fmt}")
            outputs.append({"board": board, "format": fmt, "bytes": len(binary),
                            "sha256": hashlib.sha256(binary).hexdigest()})
    report = {"schema": "wish2care.pio-local/v2", "command": "python " + " ".join(command),
              "returncode": result.returncode, "warnings": len(warnings),
              "build_log_sha256": hashlib.sha256(log).hexdigest(), "sources_sha256_lf": before,
              "outputs": outputs, "ok": True, "upload": False}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(outputs, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.build_dir, args.output)
