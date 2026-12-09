"""Compile the host HAL and core C modules with the available GCC."""
from __future__ import annotations
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import json
import re


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("--output", type=Path, default=Path("artifacts/c99/care_core_host.exe")); parser.add_argument("--report", type=Path); args = parser.parse_args(argv)
    compiler = shutil.which("gcc") or shutil.which("cc")
    if not compiler:
        print("gcc not found; host compile skipped")
        return 0
    root = Path(__file__).resolve().parents[1]; sources = [root / "wish2care/firmware_templates/common/hal_sim_host.c", *root.glob("wish2care/firmware_templates/care_*.c")]
    stub = root / "tests" / "c99_host_test_main.c"
    if not stub.is_file():
        stub = args.output.with_suffix(".main.c"); stub.parent.mkdir(parents=True, exist_ok=True); stub.write_text("int main(void){return 0;}\n", encoding="utf-8")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run([compiler, "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror", "-I", str(root / "wish2care/firmware_templates/common"), "-I", str(root / "wish2care/firmware_templates"), *map(str, sources), str(stub), "-lm", "-o", str(args.output)], text=True, capture_output=True)
    print(result.stdout, result.stderr)
    run = subprocess.run([str(args.output)], text=True, capture_output=True) if result.returncode == 0 else None
    if run:
        print(run.stdout, run.stderr)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        stdout = run.stdout if run else ""
        match = re.search(r"c99_host_assertions=(\d+)\s+failures=(\d+)", stdout)
        assertions = int(match.group(1)) if match else 0
        failures = int(match.group(2)) if match else None
        args.report.write_text(json.dumps({"schema": "wish2care.c99-host/v3", "compiler": compiler, "compile_returncode": result.returncode, "run_returncode": run.returncode if run else None, "stdout": stdout, "stderr": run.stderr if run else "", "assertions": assertions, "failures": failures, "ok": bool(result.returncode == 0 and run and run.returncode == 0 and match and assertions > 25 and failures == 0)}, indent=2) + "\n", encoding="utf-8")
    return run.returncode if run else result.returncode


if __name__ == "__main__": raise SystemExit(main())
