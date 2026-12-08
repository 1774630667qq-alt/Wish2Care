"""Run the four controlled staging cases from the 008 delivery plan.

The default mode performs a deterministic offline synthesis audit.  Passing
``--run-eda`` additionally uses the existing local Bridge and one disposable
EasyEDA project at a time.  The formal CareNode-Mini project is never opened.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import shutil
import subprocess
import time
from typing import Any

from wish2care.synthesizer import SynthesisError, SynthesizedDesign, synthesize_wish, write_synthesis_artifacts

from .bridge import BridgeClient, BridgeError, EdaSession
from .builder import build_stage_script, compare_locked_layout, export_stage, write_sha256_manifest
from .build_demo import _find_project_file, _open_and_select_project, _close_owned_project, _api_locked_snapshot


OUTPUT_DEFAULT = Path("artifacts/eda_boundary_probe/008-m3-e2e-cases")
STAGING_PREFIX = "Wish2Care CareNode-Mini Staging"



def _archive_staging_project(project_file: Path, destination: Path) -> dict[str, Any]:
    """Copy a closed disposable project and validate every source file offline."""
    project_file = project_file.resolve()
    if not project_file.is_file() or project_file.suffix.lower() != ".eprj3":
        raise ValueError(f"staging project file is missing or not an .eprj3: {project_file}")
    source_dir = project_file.parent
    destination = destination.resolve()
    expected = Path(__file__).resolve().parents[1] / "designs" / "staging" / "care_node_mini_e2e"
    if destination != expected:
        raise ValueError(f"archive path must be the staging archive {expected}")
    if source_dir == destination:
        raise ValueError("source and archive paths must be different")
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source_dir, destination)
    files = sorted(path for path in destination.rglob("*") if path.suffix.lower() in {".esch2", ".epcb2"})
    if not files:
        raise ValueError("archived project contains no .esch2 or .epcb2 source files")
    checks = []
    cli = Path(r"E:\lceda-pro\lceda-pro.exe")
    for source in files:
        completed = subprocess.run([str(cli), "format", "validate", "--file", str(source), "--lenient", "true"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False)
        try:
            envelope = json.loads(completed.stdout)
        except json.JSONDecodeError:
            envelope = {"ok": False, "parseError": "stdout is not JSON", "stdout": completed.stdout[-500:]}
        value = envelope.get("value") if isinstance(envelope, dict) else None
        checks.append({"file": str(source.relative_to(destination)).replace("\\", "/"), "exitCode": completed.returncode, "ok": envelope.get("ok") is True, "valueOk": isinstance(value, dict) and value.get("ok") is True, "error": envelope.get("error"), "response": envelope})
    if not all(item["ok"] and item["valueOk"] and item["exitCode"] == 0 for item in checks):
        raise ValueError("archived project format validation failed")
    return {"source": str(source_dir), "destination": str(destination), "fileCount": len(files), "formatValidation": checks}

def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _clean_drc(value: Any) -> bool:
    return isinstance(value, list) and not value


def _schematic_drc_clean(value: Any) -> bool:
    if not isinstance(value, list):
        return False
    return all(isinstance(item, dict) and item.get("type") == "warn" and item.get("rule") == "ATTRMATCHCODE" for item in value)


def _wait(session: EdaSession, spec, phase: str, project_uuid: str, **kwargs: Any) -> dict[str, Any]:
    if phase != "pcb_route_poll":
        print(f"{spec.board_name}: {phase}", flush=True)
    try:
        response = session.execute(build_stage_script(spec, project_uuid=project_uuid, phase=phase, **kwargs))
    except BridgeError as exc:
        raise BridgeError(f"{phase} failed: {exc}") from exc
    result = response.get("result") or {}
    if not result.get("board"):
        raise BridgeError(f"{phase} returned no board: {response}")
    return result


def _run_real_case(session: EdaSession, design: SynthesizedDesign, output: Path, *, project_uuid: str, board: dict[str, Any], baseline: SynthesizedDesign | None = None, eda_spec=None, eda_baseline=None) -> dict[str, Any]:
    spec = eda_spec or design.board_spec
    phases = ["schematic_place", "schematic_flags", "schematic_signals", "schematic_drc"]
    staged: dict[str, Any] = {}
    for phase in phases:
        if phase in {"schematic_place", "schematic_flags"}:
            baseline_refs = {item.ref for item in (eda_baseline.schematic_components if eda_baseline else ())}
            stage_refs = [item.ref for item in spec.schematic_components if item.ref not in baseline_refs]
            batches = [stage_refs[index:index + 6] for index in range(0, len(stage_refs), 6)] or [[]]
            for batch in batches:
                staged[phase] = _wait(
                    session,
                    spec,
                    phase,
                    project_uuid,
                    incremental_from=eda_baseline if eda_baseline else None,
                    component_refs=batch if batch else None,
                )
        else:
            staged[phase] = _wait(session, spec, phase, project_uuid, incremental_from=eda_baseline if eda_baseline else None)
    open_start = _wait(session, spec, "pcb_open_start", project_uuid, incremental_from=eda_baseline if eda_baseline else None)
    open_wait: dict[str, Any] = {}
    for _ in range(12):
        open_wait = _wait(session, spec, "pcb_open_wait", project_uuid, incremental_from=eda_baseline if eda_baseline else None)
        if open_wait.get("ready"):
            break
        time.sleep(2)
    if not open_wait.get("ready"):
        raise BridgeError(f"PCB did not become ready: {open_wait}")
    import_start = _wait(session, spec, "pcb_import_start", project_uuid, incremental_from=eda_baseline if eda_baseline else None)
    imported: dict[str, Any] = {}
    for _ in range(12):
        imported = _wait(session, spec, "pcb_import_wait", project_uuid, incremental_from=eda_baseline if eda_baseline else None)
        if imported.get("ready"):
            break
        time.sleep(2)
    if not imported.get("ready"):
        raise BridgeError(f"PCB import did not become ready: {imported}")
    placed = _wait(session, spec, "pcb_place", project_uuid, incremental_from=eda_baseline if eda_baseline else None)
    route_start = _wait(session, spec, "pcb_route_start", project_uuid, incremental_from=eda_baseline if eda_baseline else None)
    job_id = route_start.get("jobId")
    if not job_id:
        raise BridgeError(f"auto-routing did not return a job id: {route_start}")
    routed: dict[str, Any] = {}
    for _ in range(180):
        routed = _wait(session, spec, "pcb_route_poll", project_uuid, incremental_from=eda_baseline if eda_baseline else None, job_id=job_id)
        if routed.get("routing", {}).get("success"):
            break
        state = (routed.get("jobStatus") or {}).get("state")
        if state in {"failed", "canceled"}:
            raise BridgeError(f"auto-routing failed: {routed}")
        time.sleep(2)
    if not routed.get("routing", {}).get("success"):
        raise BridgeError(f"auto-routing did not complete: {routed}")
    if eda_baseline is not None:
        # The auto-router can leave only the incremental WATER_SENSE net a
        # fraction of a mil short of a pad. Patch that net after the normal
        # incremental route, without redrawing the existing power and ground
        # geometry.
        routed = _wait(session, spec, "pcb_route_water_patch", project_uuid, incremental_from=eda_baseline)
    snapshot = session.execute("return {components:(await eda.pcb_PrimitiveComponent.getAll()).map(c=>({ref:c.getState_Designator(),x:c.getState_X(),y:c.getState_Y(),locked:c.getState_PrimitiveLock()})),traces:(await eda.pcb_PrimitiveLine.getAll()).map(t=>({id:t.getState_PrimitiveId(),net:t.getState_Net(),start:[t.getState_StartX(),t.getState_StartY()],end:[t.getState_EndX(),t.getState_EndY()],width:t.getState_LineWidth(),locked:t.getState_PrimitiveLock()}))};").get("result")
    routed["pcbState"] = snapshot
    _write(output / "pcb-verification.json", routed)
    exports = export_stage(session, output, "Wish2Care_CareNodeMini_Staging", routed["board"])
    return {
        "status": "pass" if _schematic_drc_clean(staged["schematic_drc"].get("schematicDrc")) and _clean_drc(routed.get("pcbDrc")) and routed.get("netlistParity") is True else "blocked",
        "projectUuid": project_uuid,
        "board": {
            "name": routed["board"].get("name"),
            "schematicUuid": (routed["board"].get("schematic") or {}).get("uuid"),
            "pcbUuid": (routed["board"].get("pcb") or {}).get("uuid"),
        },
        "schematicDrc": staged["schematic_drc"].get("schematicDrc"),
        "pcbDrc": routed.get("pcbDrc"),
        "netlistParity": routed.get("netlistParity", False),
        "netlistChecks": routed.get("checked", []),
        "lockedSnapshot": _api_locked_snapshot(routed, eda_baseline or spec),
        "pcbComponentCount": len((routed.get("pcbState") or {}).get("components", [])),
        "exports": exports,
        "stageModes": {"open": open_start.get("routing", {}).get("mode"), "import": import_start.get("routing", {}).get("mode"), "place": placed.get("routing", {}).get("mode"), "route": routed.get("routing", {}).get("mode")},
    }


def _create_project(session: EdaSession, design: SynthesizedDesign, team_root: Path) -> tuple[str, Path, dict[str, Any]]:
    created_at = time.time()
    result = session.execute(build_stage_script(design.board_spec, create_project=True, phase="create"))
    created = result.get("result") or {}
    project_uuid = created.get("projectUuid")
    if not project_uuid:
        raise BridgeError(f"staging project creation returned no UUID: {result}")
    project_file = _find_project_file(team_root, STAGING_PREFIX, created_at)
    try:
        connection = _open_and_select_project(session, project_uuid, project_file)
    except Exception:
        # The project file is known even when the bridge handoff races.  Close
        # the owned CLI session before surfacing the error so a retry cannot
        # accumulate another hidden EasyEDA window.
        _close_owned_project(project_file, STAGING_PREFIX)
        raise
    # Opening the persisted project in a separate CLI session can materialize
    # a new project UUID.  The selected window is the source of truth for all
    # following document calls, so carry that UUID forward.
    selected_uuid = (connection.get("project") or {}).get("uuid") or project_uuid
    return selected_uuid, project_file, connection


def _reconnect(session: EdaSession) -> None:
    last_error: Exception | None = None
    for _ in range(6):
        try:
            session.connect()
            return
        except BridgeError as exc:
            last_error = exc
            time.sleep(2)
    if last_error:
        raise last_error


def _offline_case(design: SynthesizedDesign, output: Path) -> dict[str, Any]:
    write_synthesis_artifacts(design, output)
    return {
        "status": "offline_validated",
        "realDrc": "not_run",
        "projectName": design.board_spec.project_name,
        "componentCount": len(design.board_spec.pcb_components),
        "pinMap": design.pin_map,
        "lockedDelta": 0,
    }


def run(args: argparse.Namespace) -> int:
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    cases = [
        ("case_1_night_care", Path("tests/cases/night_care.json")),
        ("case_2_add_water_sensor", Path("tests/cases/add_water_sensor.json")),
        ("case_3_door_and_panic_care", Path("tests/cases/door_and_panic_care.json")),
    ]
    report: dict[str, Any] = {"schema": "wish2care.e2e-suite/v1", "mode": "real_eda" if args.run_eda else "offline", "stagingPrefix": STAGING_PREFIX, "cases": {}}
    designs: dict[str, SynthesizedDesign] = {}
    try:
        for name, source in cases:
            design = synthesize_wish(source)
            designs[name] = design
            report["cases"][name] = _offline_case(design, output / name)
        water = designs["case_2_add_water_sensor"]
        baseline = synthesize_wish(Path("tests/cases/night_care.json"))
        report["cases"]["case_2_add_water_sensor"]["lockedDelta"] = compare_locked_layout(baseline.board_spec, water.board_spec)
        try:
            high_risk = synthesize_wish(Path("tests/cases/high_risk_request.json"))
        except SynthesisError as exc:
            _write(output / "case_4_high_risk_request" / "blocked.json", {"status": "blocked", "exitCode": 2, "reason": str(exc), "edaWrite": False})
            report["cases"]["case_4_high_risk_request"] = {"status": "blocked", "exitCode": 2, "edaWrite": False, "reason": str(exc)}
        else:
            raise SynthesisError("high-risk fixture unexpectedly synthesized")

        if args.run_eda:
            session = EdaSession(BridgeClient(args.bridge_url, timeout=120.0), window_id=args.window_id)
            _reconnect(session)
            teams = session.execute("return await eda.dmt_Team.getAllTeamsInfo();").get("result") or []
            team_root = Path(str(teams[0].get("name"))) if teams and teams[0].get("name") else Path.home() / "Documents" / "LCEDA-Pro" / "projects"
            project_uuid, project_file, connection = _create_project(session, designs["case_1_night_care"], team_root)
            try:
                real_base = designs["case_1_night_care"].board_spec
                real_incremental = designs["case_2_add_water_sensor"].board_spec
                report["cases"]["case_1_night_care"]["eda"] = _run_real_case(session, designs["case_1_night_care"], output / "case_1_night_care", project_uuid=project_uuid, board=connection.get("boards", [{}])[0], eda_spec=real_base)
                report["cases"]["case_2_add_water_sensor"]["eda"] = _run_real_case(session, designs["case_2_add_water_sensor"], output / "case_2_add_water_sensor", project_uuid=project_uuid, board=connection.get("boards", [{}])[0], baseline=designs["case_1_night_care"], eda_spec=real_incremental, eda_baseline=real_base)
                before = report["cases"]["case_1_night_care"]["eda"]["lockedSnapshot"]
                after = report["cases"]["case_2_add_water_sensor"]["eda"]["lockedSnapshot"]
                report["cases"]["case_2_add_water_sensor"]["apiLockedDelta"] = 0 if before == after else 1
                if before != after:
                    raise BridgeError("incremental PCB locked snapshot changed")
                # Keep the same hidden CLI session for the independent Case 3
                # board.  A second disposable session made the Bridge window
                # list grow during a single suite run and obscured which
                # window was safe to select.  Board2 keeps the project
                # boundary explicit while reusing the temporary project.
                case3_spec = replace(designs["case_3_door_and_panic_care"].board_spec, board_name="Board2")
                case3_create = session.execute(build_stage_script(case3_spec, project_uuid=project_uuid, phase="create"))
                case3_board = (case3_create.get("result") or {}).get("board")
                if not case3_board:
                    raise BridgeError(f"case 3 staging board creation returned no board: {case3_create}")
                case3_design = replace(designs["case_3_door_and_panic_care"], board_spec=case3_spec)
                report["cases"]["case_3_door_and_panic_care"]["eda"] = _run_real_case(session, case3_design, output / "case_3_door_and_panic_care", project_uuid=project_uuid, board=case3_board, eda_spec=case3_spec)
            finally:
                _close_owned_project(project_file, STAGING_PREFIX)
            if any(item.get("eda", {}).get("status") != "pass" for key, item in report["cases"].items() if key != "case_4_high_risk_request"):
                raise BridgeError("real cases failed; archive and cleanup prohibited")
            if args.archive_project_dir:
                report["archive"] = _archive_staging_project(project_file, Path(args.archive_project_dir))
            if args.cleanup_temp_project:
                cleanup = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(Path("tools/eda_boundary/cleanup-temp-projects.ps1").resolve()), "-Execute"], capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
                report["cleanup"] = {"exitCode": cleanup.returncode, "stdout": cleanup.stdout[-4000:], "stderr": cleanup.stderr[-1000:]}
        accepted_statuses = {"offline_validated", "pass"}
        normal_cases_ok = True
        for key, item in report["cases"].items():
            if key == "case_4_high_risk_request":
                continue
            if item.get("status") not in accepted_statuses:
                normal_cases_ok = False
                break
            if args.run_eda and item.get("eda", {}).get("status") != "pass":
                normal_cases_ok = False
                break
        high_risk_ok = report["cases"].get("case_4_high_risk_request", {}).get("status") == "blocked" and report["cases"].get("case_4_high_risk_request", {}).get("exitCode") == 2 and report["cases"].get("case_4_high_risk_request", {}).get("edaWrite") is False
        report["status"] = "pass" if normal_cases_ok and high_risk_ok else "blocked"
    except (BridgeError, OSError, SynthesisError, ValueError) as exc:
        report["status"] = "blocked"
        report["error"] = str(exc)
    _write(output / "e2e-report.json", report)
    write_sha256_manifest(output, output / "sha256-manifest.json")
    return 0 if report["status"] == "pass" else 2


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the controlled Wish2Care staging E2E cases")
    parser.add_argument("--output", default=str(OUTPUT_DEFAULT))
    parser.add_argument("--run-eda", action="store_true", help="also run the disposable local EasyEDA build")
    parser.add_argument("--bridge-url", default="http://127.0.0.1:49620")
    parser.add_argument("--window-id", default=None)
    parser.add_argument("--archive-project-dir", default=None, help="copy the closed staging project to a repository staging directory")
    parser.add_argument("--cleanup-temp-project", action="store_true", help="run the guarded PowerShell cleanup after closing the staging session")
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
