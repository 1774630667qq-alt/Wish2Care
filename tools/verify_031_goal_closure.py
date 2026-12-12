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

    board_names = ("CareCore-Hub", "CareSentinel-Wet", "CarePager-Mate")

    def schematic_status(board_name: str) -> tuple[bool, Path]:
        candidates = [
            EVIDENCE / "live-032-boards" / board_name / "summary.json",
            EVIDENCE / "live-030-boards" / board_name / "summary.json",
        ]
        path = next((item for item in candidates if item.exists()), candidates[-1])
        record = read_json(path)
        drc = record.get("schematicDrc")
        if isinstance(drc, list):
            drc_ok = not drc
        elif isinstance(drc, dict):
            drc_ok = drc.get("status") == "pass" and int(drc.get("issueCount", 0)) == 0 and int(drc.get("fatalErrorCount", 0)) == 0
        else:
            drc_ok = False
        parity = record.get("netlistParity")
        parity_ok = parity is True or (
            isinstance(parity, dict)
            and parity.get("status") == "pass"
            and parity.get("value") is True
        )
        return drc_ok and parity_ok, path

    sch_checks = []
    for board_name in board_names:
        passed_board, path = schematic_status(board_name)
        sch_checks.append({"board": board_name, "pass": passed_board, "evidence": path.as_posix()})
    gates.append(gate("GATE_04_LIVE_SCH_DRC_AND_PARITY", all(item["pass"] for item in sch_checks), sch_checks, "each real board must report zero schematic issues and netlist parity=true"))

    route_checks = []
    for board_name in board_names:
        route_path = EVIDENCE / "live-routing" / board_name / "routing-result.json"
        result = read_json(route_path)
        dsn = EVIDENCE / "live-routing" / board_name / f"{board_name}.dsn"
        ses = EVIDENCE / "live-routing" / board_name / f"{board_name}.ses"
        ses_import = result.get("sesImport", {})
        freerouting = result.get("freeRouting", {})
        drc_groups = ses_import.get("drcGroups") or []
        board_pass = (
            route_path.exists()
            and dsn.exists() and dsn.stat().st_size > 0
            and ses.exists() and ses.stat().st_size > 0
            and freerouting.get("processState") == "COMPLETED"
            and freerouting.get("unrouted") == 0
            and ses_import.get("ratlinesAfterSes") == 0
            and not drc_groups
        )
        route_checks.append({"board": board_name, "pass": board_pass, "evidence": route_path.as_posix(), "dsn": dsn.exists(), "ses": ses.exists(), "unrouted": freerouting.get("unrouted"), "ratlinesAfterSes": ses_import.get("ratlinesAfterSes"), "drcGroups": drc_groups})
    gates.append(gate("GATE_05_LIVE_FREEROUTING_AND_PCB_DRC", all(item["pass"] for item in route_checks), route_checks, "each real board must have a non-empty DSN/SES pair, zero unrouted connections, and zero PCB DRC groups"))

    manufacturing = ("schematic.png", "pcb.png", "gerber.zip", "bom.csv", "pick-and-place.csv")
    asset_checks = {}
    for board_name in board_names:
        roots = [EVIDENCE / "live-manufacturing" / board_name, EVIDENCE / "live-routing" / board_name]
        asset_checks[board_name] = {asset: next((path.as_posix() for root in roots for path in [root / asset] if path.exists() and path.stat().st_size > 0), None) for asset in manufacturing}
    panel_candidates = [
        EVIDENCE / "live-manufacturing" / "CareCore-Overlay" / "panel.png",
        EVIDENCE / "live-routing" / "CareCore-Overlay" / "panel.png",
    ]
    panel_path = next((path for path in panel_candidates if path.exists() and path.stat().st_size > 0), panel_candidates[0])
    all_assets = all(all(value for value in board_assets.values()) for board_assets in asset_checks.values()) and panel_path.exists() and panel_path.stat().st_size > 0
    asset_checks["CareCore-Overlay"] = {"panel.png": panel_path.as_posix() if panel_path.exists() and panel_path.stat().st_size > 0 else None}
    gates.append(gate("GATE_06_MANUFACTURING_AND_PNG_ASSETS", all_assets, asset_checks, "all three boards and the overlay must contain real non-empty manufacturing and PNG assets"))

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
    generated_receipts = {
        "artifacts/eda_boundary_probe/032-goal-mode-production-closure/goal-closure-12-gates.json",
        "artifacts/eda_boundary_probe/032-goal-mode-production-closure/sha256-manifest.json",
    }
    dirty_paths = [
        line[3:].strip().replace("\\", "/")
        for line in status_out.splitlines()
        if len(line) >= 4 and line[3:].strip().replace("\\", "/") not in generated_receipts
    ]
    clean = status_code == 0 and not dirty_paths
    gates.append(gate("GATE_12_PYTEST_150_AND_CLEAN_GIT", code == 0 and passed >= 150 and clean, {"pytest_returncode": code, "pytest_output_tail": out[-500:], "passed": passed, "git_clean": clean, "ignored_generated_receipts": sorted(set(generated_receipts) & {line[3:].strip().replace("\\", "/") for line in status_out.splitlines() if len(line) >= 4})}, "working tree must be clean after the final commit except for this run's generated receipts" if not clean else ""))

    result = {"schema": "wish2care.goal-closure/v1", "gates": gates, "passed": sum(item["pass"] for item in gates), "total": len(gates), "ok": all(item["pass"] for item in gates), "evidence_root": EVIDENCE.as_posix()}
    (EVIDENCE / "goal-closure-12-gates.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest = {"algorithm": "SHA-256", "files": {str(path.relative_to(EVIDENCE)).replace("\\", "/"): hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(EVIDENCE.rglob("*")) if path.is_file() and path.name != "sha256-manifest.json"}}
    (EVIDENCE / "sha256-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
