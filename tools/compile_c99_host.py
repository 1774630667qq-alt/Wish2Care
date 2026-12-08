"""Compile the host HAL and core C modules with the available GCC."""
from __future__ import annotations
import argparse
from pathlib import Path
import shutil
import subprocess
import sys


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("--output", type=Path, default=Path("artifacts/c99/care_core_host.exe")); args = parser.parse_args(argv)
    compiler = shutil.which("gcc") or shutil.which("cc")
    if not compiler:
        print("gcc not found; host compile skipped")
        return 0
    root = Path(__file__).resolve().parents[1]; sources = [root / "wish2care/firmware_templates/common/hal_sim_host.c", *root.glob("wish2care/firmware_templates/care_*.c")]
    stub = args.output.with_suffix(".main.c"); stub.parent.mkdir(parents=True, exist_ok=True); stub.write_text("int main(void){return 0;}\n", encoding="utf-8")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run([compiler, "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror", "-I", str(root / "wish2care/firmware_templates/common"), "-I", str(root / "wish2care/firmware_templates"), *map(str, sources), str(stub), "-lm", "-o", str(args.output)], text=True, capture_output=True)
    print(result.stdout, result.stderr)
    return result.returncode


if __name__ == "__main__": raise SystemExit(main())
