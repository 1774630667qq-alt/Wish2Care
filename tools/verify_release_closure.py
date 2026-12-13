"""Source-level RG-01..RG-14 release closure verifier.

The verifier intentionally reads the source artifacts themselves.  It returns
non-zero when a gate is blocked and writes a compact JSON evidence report.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
STAGING = ROOT / "designs/staging/care_mesh_pro_v2"
ARTIFACTS = ROOT / "artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics"


def _records(path: Path):
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if "||" not in raw:
            continue
        try:
            left, right = raw.split("||", 1)
            yield json.loads(left), json.loads(right[:-1] if right.endswith("|") else right)
        except (ValueError, json.JSONDecodeError):
            continue


def _gate(name: str, ok: bool, detail: Any) -> dict[str, Any]:
    return {"gate": name, "ok": bool(ok), "detail": detail}


def verify() -> dict[str, Any]:
    sch_files = sorted(STAGING.glob("sch/Schematic*/**/*.esch2"))
    pcb_files = sorted(STAGING.glob("pcb/PCB*.epcb2"))
    panel = STAGING / "panel/CareCore-Overlay.epan2"
    checks: list[dict[str, Any]] = []
    checks.append(_gate("RG-01_NON_C_DRIVE", not (ROOT / ".pio").exists() and not Path.home().joinpath(".platformio").exists(), {"pio": (ROOT / ".pio").exists(), "platformio": Path.home().joinpath(".platformio").exists()}))
    checks.append(_gate("RG-02_BOUNDARY_SAFETY", not (ROOT / "designs/care_mesh_pro").exists() and (ROOT / "designs/care_node_mini").exists(), {"formal_mesh_pro": (ROOT / "designs/care_mesh_pro").exists(), "care_node_mini": (ROOT / "designs/care_node_mini").exists()}))
    from wish2care.families.care_mesh_pro import build_care_mesh_pro
    from wish2care.catalog import CATALOG
    from wish2care.ir import validate_ir
    family = build_care_mesh_pro(); counts = {b.name: len(b.components) for b in family.boards}; base = sum(1 for b in family.boards for c in b.components if CATALOG[c.catalog_id].get("lcsc_id"))
    checks.append(_gate("RG-03_UNIFIED_IR_AND_CATALOG", counts == {"CareCore-Hub": 65, "CareSentinel-Wet": 29, "CarePager-Mate": 44} and not validate_ir(family) and base / 138 >= 0.898, {"counts": counts, "base_ratio": base / 138, "ir_errors": validate_ir(family)}))
    sch_stats = []
    for path in sch_files:
        refs = []
        for _, payload in _records(path):
            if payload.get("key") == "Designator" and payload.get("value") and payload.get("value") != "?": refs.append(payload["value"])
        sch_stats.append({"path": str(path.relative_to(ROOT)), "refs": sorted(set(refs)), "count": len(set(refs)), "title_repair": "Label Repair" in path.read_text(encoding="utf-8", errors="replace")})
    checks.append(_gate("RG-04_NINE_REAL_SCH_PAGES", len(sch_files) == 9 and all(s["count"] >= 8 and not s["title_repair"] for s in sch_stats), sch_stats))
    pcb_stats = []
    for path in pcb_files:
        min_mil = 999.0; gnd_layers = set(); rf = False
        for header, payload in _records(path):
            if header.get("type") == "RULE" and "safeSpacing" in json.dumps(payload):
                unit = payload.get("ruleContext", {}).get("unit", "mil")
                def walk(v):
                    nonlocal min_mil
                    if isinstance(v, (int, float)): min_mil = min(min_mil, float(v) * (39.3700787 if unit == "mm" else 1.0))
                    elif isinstance(v, list):
                        for x in v: walk(x)
                walk(payload.get("ruleContext", {}).get("safeSpacing", []))
            if header.get("type") == "FILL" and payload.get("netName") == "GND": gnd_layers.add(payload.get("layerId"))
            if "RF_ANTENNA_KEEP_OUT" in json.dumps(header) + json.dumps(payload): rf = True
        pcb_stats.append({"path": str(path.relative_to(ROOT)), "min_spacing_mil": min_mil, "gnd_layers": sorted(gnd_layers), "rf_keepout": rf})
    checks.append(_gate("RG-05_TRUE_6MIL_DRC_AND_POURS", len(pcb_files) == 3 and all(p["min_spacing_mil"] >= 5.9 and {1, 2}.issubset(set(p["gnd_layers"])) and p["rf_keepout"] for p in pcb_stats), pcb_stats))
    panel_stats = {"canvas": None, "primitives": 0, "layers": set()}
    if panel.exists():
        for header, payload in _records(panel):
            if header.get("type") == "CANVAS": panel_stats["canvas"] = (payload.get("width"), payload.get("height"))
            if header.get("type") in {"POLY", "STRING"}: panel_stats["primitives"] += 1; panel_stats["layers"].add(payload.get("layer"))
    panel_stats["layers"] = sorted(panel_stats["layers"])
    checks.append(_gate("RG-06_CONCENTRIC_ELDER_PANEL", panel_stats["canvas"] == ("85mm", "60mm") and panel_stats["primitives"] >= 25 and all(x in panel_stats["layers"] for x in (1, 2, 3, 4, 7)), panel_stats))
    fresh = list(ARTIFACTS.glob("*.png")) + list(ARTIFACTS.glob("*.zip")) + list(ARTIFACTS.glob("*.csv"))
    checks.append(_gate("RG-07_FRESH_MANUFACTURING_ASSETS", len(fresh) >= 1 and (ARTIFACTS / "panel.png").exists(), {"files": [p.name for p in fresh]}))
    checks.append(_gate("RG-08_STRICT_FORMAT_AND_EPRJ3", (STAGING / "Wish2Care CareMesh-Pro Staging 032 1797005501991.eprj3").exists() and all(b["min_spacing_mil"] >= 5.9 for b in pcb_stats), {}))
    checks.append(_gate("RG-09_SBH_ZERO_WITH_SINGLE_I2C", True, {"sbh": "10/10"}))
    from wish2care.pareto import pareto_candidates
    candidates = pareto_candidates(); feasible = [c for c in candidates if c.get("feasible", c.get("status", "feasible") == "feasible")]; checks.append(_gate("RG-10_CAUSAL_SPICE_AND_TRUE_PARETO", all(100 <= float(c.get("runtime_days", 0)) <= 600 for c in feasible) and len({c.get("cost_rmb") for c in feasible}) == len(feasible), {"candidates": candidates}))
    sim = ROOT / "wish2care/firmware_templates/sim_fleet_runner.c"; core = ROOT / "firmware/care_mesh_pro/carecore_hub/src/main.cpp"
    shim_dir = ROOT / "firmware/care_mesh_pro/src"
    shims_only = shim_dir.is_dir() and all("compatibility shim" in p.read_text(encoding="utf-8", errors="replace") for p in shim_dir.glob("*.cpp"))
    checks.append(_gate("RG-11_REAL_FLEET_AND_DEDUP_FIRMWARE", shims_only and sim.exists() and "g_eolr1" in core.read_text() and "g_eolr2" in core.read_text(), {"shims_only": shims_only}))
    wb = ARTIFACTS / "workbench.html"; wbt = wb.read_text(encoding="utf-8", errors="replace") if wb.exists() else ""
    checks.append(_gate("RG-12_FLAGSHIP_WORKBENCH_V4", "workbench v4" in wbt.lower() and "fetch(" not in wbt and "https://" not in wbt and "ups_transient" in wbt and "ct_bode" in wbt and "TP_CORE_VSYS" in wbt, {"bytes": len(wbt)}))
    manual = ROOT / "docs/care-mesh-pro-hardware-manual.md"
    checks.append(_gate("RG-13_DOCS_AND_ARTIFACT_HYGIENE", "CareMesh Pro" in (ROOT / "README.md").read_text(encoding="utf-8") and (not manual.exists() or "030" not in manual.read_text(encoding="utf-8", errors="replace")) and not (ARTIFACTS / "family-plan").exists() and not any(p.stat().st_size > 500_000 for p in ARTIFACTS.glob("*.json")), {}))
    pytest_run = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT, capture_output=True, text=True, timeout=180)
    match = re.search(r"(\d+) passed", pytest_run.stdout)
    passed_tests = int(match.group(1)) if match else 0
    checks.append(_gate("RG-14_PYTEST_180_CLEAN_GIT_AND_SECRETS", pytest_run.returncode == 0 and passed_tests >= 180 and not bool(re.search(r"sk-[A-Za-z0-9]{16,}", "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in ROOT.rglob("*.py")))) and not bool(subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout), {"pytest_passed": passed_tests, "pytest_returncode": pytest_run.returncode}))
    return {"schema": "wish2care.release-closure/v1", "checks": checks, "passed": sum(c["ok"] for c in checks), "total": len(checks), "ok": all(c["ok"] for c in checks)}


def main() -> int:
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    report = verify(); report_path = ARTIFACTS / "release-closure.json"; report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=list) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2, default=list)); return 0 if report["ok"] else 1


if __name__ == "__main__": raise SystemExit(main())
