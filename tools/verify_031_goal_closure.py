"""Run the deterministic GM-1..GM-7 closure gates without hiding live failures."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
EVIDENCE = ROOT / "artifacts/eda_boundary_probe/032-goal-mode-production-closure"
STAGING = ROOT / "designs/staging/care_mesh_pro_v2"
PYTHON = Path(r"D:\Wish2Care_Toolchains\venv\Scripts\python.exe")


def read_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def gate(name: str, passed: bool, evidence: Any = None, reason: str = "") -> dict[str, Any]:
    result = {"name": name, "pass": bool(passed), "reason": reason}
    if evidence is not None:
        result["evidence"] = evidence
    return result


def run(command: list[str], timeout: int = 180) -> tuple[int, str, str]:
    try:
        completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
        return completed.returncode, completed.stdout, completed.stderr
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 127, "", str(exc)


def main() -> int:
    doctor_path = EVIDENCE / "doctor-toolchain.json"
    doctor = read_json(doctor_path)
    platformio_cache = Path(os.environ.get("USERPROFILE", r"C:\Users\17746")) / ".platformio"
    pio_residue = list(ROOT.rglob(".pio"))
    gates: list[dict[str, Any]] = []
    gates.append(gate("GATE_01_NON_C_DRIVE", bool(doctor.get("ok")) and doctor.get("non_c_drive_verified") is True and not platformio_cache.exists() and not pio_residue, doctor_path.as_posix(), "toolchain doctor, cache and repository residue"))

    diff_code, diff_out, _ = run(["git", "diff", "--quiet", "--", "designs/care_node_mini"])
    formal_dir = ROOT / "designs/care_mesh_pro"
    gates.append(gate("GATE_02_LEGACY_UNTOUCHED", diff_code == 0 and not formal_dir.exists(), {"legacy_diff_exit": diff_code, "formal_dir_exists": formal_dir.exists()}))

    from wish2care.families.care_mesh_pro import build_care_mesh_pro
    from wish2care.ir import validate_ir
    family = build_care_mesh_pro()
    counts = {board.name: len(board.components) for board in family.boards}
    total = sum(counts.values())
    # Use the audited catalog classification as the source of truth.  The
    # legacy suffix heuristic under-counted valid Basic Part entries such as
    # connectors, LEDs, transistors, and protection devices.
    from wish2care.catalog import CATALOG
    basic = sum(1 for board in family.boards for item in board.components
                if CATALOG.get(item.catalog_id, {}).get("library_class") == "Basic Part")
    ir_ok = counts == {"CareCore-Hub": 65, "CareSentinel-Wet": 29, "CarePager-Mate": 44} and total == 138 and not validate_ir(family) and basic / total >= 0.70
    gates.append(gate("GATE_03_FAMILY_IR_ZERO_FLOATING", ir_ok, {"counts": counts, "total": total, "basic_part_ratio": basic / total, "validate_ir": validate_ir(family)}))

    live_board_records = [EVIDENCE / "live-030-boards" / name / "schematic_drc.json" for name in ("CareCore-Hub", "CareSentinel-Wet", "CarePager-Mate")]
    live_sch_ok = all(not read_json(path).get("schematicDrc", []) for path in live_board_records)
    gates.append(gate("GATE_04_LIVE_SCH_DRC_AND_PARITY", live_sch_ok, [path.as_posix() for path in live_board_records], "030 staging import/parity records are retained as failures" if not live_sch_ok else ""))

    routing = read_json(EVIDENCE / "freerouting-smoke.json")
    board_route_assets = list(EVIDENCE.rglob("*.dsn")) + list(EVIDENCE.rglob("*.ses"))
    gates.append(gate("GATE_05_LIVE_FREEROUTING_AND_PCB_DRC", bool(routing.get("board_dsn")) and len(board_route_assets) >= 6 and routing.get("pcb_drc") is True, routing, "only standalone FreeRouting fixture smoke exists" if not (routing.get("board_dsn")) else ""))

    manufacturing = ["schematic.png", "pcb.png", "panel.png", "gerber.zip", "bom.csv", "pick-and-place.csv"]
    asset_status = {name: [path.as_posix() for path in EVIDENCE.rglob(name)] for name in manufacturing}
    gates.append(gate("GATE_06_MANUFACTURING_AND_PNG_ASSETS", all(asset_status.values()) and all(Path(p).stat().st_size > 0 for paths in asset_status.values() for p in paths), asset_status))

    closure = read_json(EVIDENCE / "eprj3-closure.json")
    formats = read_json(EVIDENCE / "format-validation.json")
    format_rows = formats if isinstance(formats, list) else []
    format_ok = bool(closure.get("ok")) and bool(format_rows) and all(row.get("outer_ok") is True and row.get("value_ok") is True for row in format_rows)
    gates.append(gate("GATE_07_FORMAT_AND_EPRJ3_VALID", format_ok, {"eprj3": closure.get("ok"), "format": [{"file": row.get("file"), "outer_ok": row.get("outer_ok"), "value_ok": row.get("value_ok")} for row in format_rows]}))

    sbh = read_json(EVIDENCE / "live-epcb2-sbh-audit.json")
    gates.append(gate("GATE_08_LIVE_EPCB2_SBH_ZERO", sbh.get("allSbhsZero") is True and sbh.get("fixtures", {}).get("summary", {}).get("positive_pass") == 10 and sbh.get("fixtures", {}).get("summary", {}).get("negative_pass") == 10, {"allSbhsZero": sbh.get("allSbhsZero"), "fixtures": sbh.get("fixtures", {}).get("summary")}, "live .epcb2 retains SBH-004 violations" if sbh.get("allSbhsZero") is not True else ""))

    spice = read_json(EVIDENCE / "ngspice-circuits.json")
    from wish2care.pareto import build_pareto_report
    pareto = build_pareto_report()
    gates.append(gate("GATE_09_CAUSAL_SPICE_AND_PARETO", spice.get("ok") is True and bool(pareto.get("nondominated")), {"spice_ok": spice.get("ok"), "nondominated": len(pareto.get("nondominated", []))}))

    pio = read_json(EVIDENCE / "pio-esp32-binaries-report.json")
    fleet = read_json(EVIDENCE / "theater-trace.json")
    binaries_ok = pio.get("buildStatus") == "passed" and len(pio.get("binaries", [])) == 3 and all(item.get("elfExists") and item.get("binExists") and item.get("elfSha256") and item.get("binSha256") for item in pio.get("binaries", []))
    gates.append(gate("GATE_10_FLEET_COSIM_AND_PIO_BINARIES", fleet.get("ok") is True and binaries_ok, {"fleet_ok": fleet.get("ok"), "pio_build": pio.get("buildStatus"), "binary_count": len(pio.get("binaries", []))}))

    workbench = EVIDENCE / "workbench.html"
    html = workbench.read_text(encoding="utf-8", errors="replace") if workbench.exists() else ""
    inline_ok = workbench.exists() and "fetch(" not in html and "https://" not in html and "wish2care.theater-trace" in html and '"sbh"' in html and '"certificates"' in html
    gates.append(gate("GATE_11_INLINE_WORKBENCH_V3", inline_ok, {"path": workbench.as_posix(), "bytes": workbench.stat().st_size if workbench.exists() else 0, "external_fetches": html.count("fetch(")}))

    code, out, err = run([str(PYTHON), "-m", "pytest", "-q"], timeout=600)
    match = re.search(r"(\d+)\s+passed\b", out)
    passed = int(match.group(1)) if match else 0
    status_code, status_out, _ = run(["git", "status", "--porcelain"])
    clean = status_code == 0 and not status_out.strip()
    gates.append(gate("GATE_12_PYTEST_150_AND_CLEAN_GIT", code == 0 and passed >= 150 and clean, {"pytest_returncode": code, "pytest_output_tail": out[-500:], "passed": passed, "git_clean": clean}, "working tree must be clean after the final commit" if not clean else ""))

    manifest = {"algorithm": "SHA-256", "files": {str(path.relative_to(EVIDENCE)).replace("\\", "/"): hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(EVIDENCE.rglob("*")) if path.is_file() and path.name != "sha256-manifest.json"}}
    (EVIDENCE / "sha256-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    result = {"schema": "wish2care.goal-closure/v1", "gates": gates, "passed": sum(item["pass"] for item in gates), "total": len(gates), "ok": all(item["pass"] for item in gates), "evidence_root": EVIDENCE.as_posix()}
    (EVIDENCE / "goal-closure-12-gates.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
