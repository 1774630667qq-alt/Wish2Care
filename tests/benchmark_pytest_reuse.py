"""Reproduce the targeted before/after cost of repeated pytest work."""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import time
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from conftest import _SessionReuse
from wish2care import spice_verifier, workbench
from wish2care.sim import mixed_signal_theater


def _run_workload(api, root: Path, originals):
    build_workbench = api.build_workbench if api else originals["build_workbench"]
    run_theater = api.run_theater if api else originals["run_theater"]
    verify_circuits = api.verify_circuits if api else originals["verify_circuits"]
    summary = {"build_workbench": 0, "run_theater": 0, "verify_circuits": 0}

    for index in range(2):
        output = root / "workbench" / str(index) / "workbench.html"
        result = build_workbench(output)
        assert result["artifact_schema"].endswith("/v4")
        assert output.is_file() and (output.parent / "theater-trace.json").is_file()
        summary["build_workbench"] += 1

    for index in range(2):
        output = root / "theater" / f"trace-{index}.json"
        result = run_theater(output)
        assert result["ok"] and json.loads(output.read_text(encoding="utf-8")) == result
        summary["run_theater"] += 1

    for _ in range(2):
        result = verify_circuits(output_dir=root / "spice")
        assert result["ok"]
        summary["verify_circuits"] += 1

    return summary


def main() -> int:
    temp_root = Path(os.environ.get("TMP", ""))
    if not str(temp_root) or "wish2care_toolchains" not in str(temp_root).lower():
        raise RuntimeError("Set TMP to D:/Wish2Care_Toolchains/tmp before running this benchmark")
    temp_root.mkdir(parents=True, exist_ok=True)
    originals = {"build_workbench": workbench.build_workbench,
                 "run_theater": mixed_signal_theater.run_theater,
                 "verify_circuits": spice_verifier.verify_circuits}
    before_seconds = after_seconds = None
    before_checks = after_checks = None
    reuse_stats = {}
    error = None
    os.environ.setdefault("WISH2CARE_TOOLCHAIN_ROOT", str(temp_root.parent))

    try:
        with tempfile.TemporaryDirectory(prefix="pytest-reuse-before-", dir=temp_root) as before_dir:
            started = time.perf_counter()
            before_checks = _run_workload(None, Path(before_dir), originals)
            before_seconds = time.perf_counter() - started
        reuse = _SessionReuse()
        with tempfile.TemporaryDirectory(prefix="pytest-reuse-after-", dir=temp_root) as after_dir:
            started = time.perf_counter()
            after_checks = _run_workload(reuse, Path(after_dir), originals)
            after_seconds = time.perf_counter() - started
        reuse_stats = reuse.stats
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"

    expected_calls = {"build_workbench": 2, "run_theater": 2, "verify_circuits": 2}
    cache_hits = {name: reuse_stats.get(name, {}).get("hits", 0) for name in expected_calls}
    ok = bool(before_checks == expected_calls and after_checks == expected_calls
              and before_seconds is not None and after_seconds is not None
              and after_seconds < before_seconds
              and all(cache_hits[name] > 0 and reuse_stats[name]["misses"] == 1
                      for name in expected_calls) and error is None)
    report = {
        "schema": "wish2care.pytest-reuse-benchmark/v1",
        "ok": ok,
        "before_seconds": before_seconds,
        "after_seconds": after_seconds,
        "method": "time.perf_counter wall time for the same sequential workload; baseline calls production functions directly, optimized pass uses SHA-256 content-addressed session reuse and stores only successful results.",
        "scope": "one Python process, same repository inputs and toolchain; two build_workbench outputs, two run_theater traces, and two verify_circuits reports. Output destinations are isolated per pass.",
        "reproduce": "python -B tests/benchmark_pytest_reuse.py (TMP, TEMP, TMPDIR set to D:/Wish2Care_Toolchains/tmp)",
        "workload_calls": expected_calls,
        "checks": {"before": before_checks, "after": after_checks},
        "cache_hits": cache_hits,
        "cache_stats": reuse_stats,
        "error": error,
    }
    artifact = Path(__file__).resolve().parents[1] / "artifacts/v3/039-m0-m1-foundation-and-synthesis/pytest-reuse.json"
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
