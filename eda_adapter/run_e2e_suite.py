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
import tempfile
import time
from typing import Any

from wish2care.synthesizer import SynthesisError, SynthesizedDesign, synthesize_wish, write_synthesis_artifacts

from .bridge import BridgeClient, BridgeError, EdaSession
from .builder import build_stage_script, compare_locked_layout, export_stage, write_sha256_manifest
from .build_demo import CLI_PATH, _find_project_file, _open_and_select_project, _close_owned_project, _api_locked_snapshot, _cli_sessions


OUTPUT_DEFAULT = Path("artifacts/eda_boundary_probe/008-m3-e2e-cases")
STAGING_PREFIX = "Wish2Care CareNode-Mini Staging"
PCB_COUNTS = {"Board1": 31, "Board2": 24}


def _clear_output_artifacts(output: Path) -> None:
    """Remove only this suite's previous case outputs before a new run."""
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    for name in (
        "case_1_night_care",
        "case_2_add_water_sensor",
        "case_3_door_and_panic_care",
        "case_4_high_risk_request",
        "e2e-report.json",
        "sha256-manifest.json",
    ):
        target = output / name
        if target.resolve().parent != output or target.resolve().name != name:
            raise ValueError(f"case output resolves outside its requested path: {target}")
        if target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()


def _persist_staging_documents(session: EdaSession, project_uuid: str, project_file: Path) -> dict[str, Any]:
    """Save both staging boards and wait for their schematic/PCB sources."""
    project_json = json.dumps(project_uuid)
    boards_json = json.dumps(list(PCB_COUNTS))
    code = f"""
const wanted=new Set({boards_json});
const project=await eda.dmt_Project.getCurrentProjectInfo();
if(project?.uuid!=={project_json}) throw new Error('staging project changed before save');
const boards=(project?.data||[]).filter(item=>item.itemType==='Board'&&wanted.has(item.name));
if(boards.length!==wanted.size) throw new Error('staging boards missing before persistence: '+JSON.stringify({{wanted:[...wanted],found:boards.map(item=>item.name)}}));
const saved=[];
for(const board of boards){{
  const page=(board.schematic?.page||[])[0];
  const pcb=board.pcb;
  if(!page||!pcb) throw new Error('staging board documents missing: '+board.name);
  const schTab=await eda.dmt_EditorControl.openDocument(page.uuid);
  if(!await eda.dmt_EditorControl.waitForDocumentReady(schTab,60000)) throw new Error('schematic not ready before persistence: '+board.name);
  if(!await eda.sch_Document.save()) throw new Error('schematic save failed: '+board.name);
  const schConsistency=await eda.sch_Document.waitForAllDocsConsistent({{timeoutMs:60000}});
  if(!schConsistency?.ok) throw new Error('schematic consistency failed before persistence: '+board.name);
  const schPersist=await eda.sch_SourceDocument.waitForPersistReady({{projectId:{project_json},timeoutMs:60000}});
  if(!schPersist?.ok) throw new Error('schematic persist failed: '+JSON.stringify(schPersist));
  const pcbTab=await eda.dmt_EditorControl.openDocument(pcb.uuid);
  if(!await eda.dmt_EditorControl.waitForDocumentReady(pcbTab,60000)) throw new Error('PCB not ready before persistence: '+board.name);
  const pcbSaved=await eda.pcb_Document.save();
  if(!pcbSaved) throw new Error('PCB save failed: '+board.name);
  const pcbPersistApi=eda.pcb_SourceDocument?.waitForPersistReady;
  const pcbPersist=typeof pcbPersistApi==='function'
    ? await pcbPersistApi.call(eda.pcb_SourceDocument,{{projectId:{project_json},timeoutMs:60000}})
    : {{method:'disk-record-check'}};
  if(typeof pcbPersistApi==='function' && pcbPersist!==true && !pcbPersist?.ok) throw new Error('PCB persist failed: '+board.name);
  saved.push({{board:board.name,schematicUuid:page.uuid,pcbUuid:pcb.uuid,schematicPersist:schPersist,pcbSaved,pcbPersist}});
}}
return {{projectUuid:project.uuid,projectName:project.friendlyName,boards:saved}};
""".replace("\n", " ")
    result = session.execute(code).get("result") or {}
    if (result.get("projectUuid") != project_uuid or result.get("projectName") != project_file.stem
            or {board["board"] for board in result["boards"]} != set(PCB_COUNTS)):
        raise BridgeError(f"staging persistence did not cover both boards: {result}")
    deadline = time.monotonic() + 60
    while True:
        try:
            result["recordCounts"] = _document_counts(project_file.parent, result)
            return result
        except (ValueError, OSError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.5)


def _document_counts(root: Path, persistence: dict[str, Any]) -> dict[str, int]:
    """Match the active document UUID and count only records in its section."""
    counts = {}
    for board in persistence["boards"]:
        name = board["board"]
        number = name.removeprefix("Board")
        for relative, doc_type, uuid in (
            (f"pcb/PCB{number}.epcb2", "PCB", board["pcbUuid"]),
            (f"sch/Schematic{number}/P1.esch2", "SCH_PAGE", board["schematicUuid"]),
        ):
            active = found = False
            components = 0
            with (root / relative).open(encoding="utf-8") as stream:
                for line in stream:
                    header, payload = line.rstrip("\r\n").split("||", 1)
                    kind = json.loads(header)["type"]
                    if kind == "DOCHEAD":
                        doc = json.loads(payload.removesuffix("|"))
                        active = doc["docType"] == doc_type
                        if active:
                            if found or doc["uuid"] != uuid:
                                raise ValueError(f"mismatched main document in {relative}")
                            found = True
                    elif active and kind == "COMPONENT":
                        components += 1
            if not components or (doc_type == "PCB" and components != PCB_COUNTS[name]):
                raise ValueError(f"{relative} contains {components} main-document components")
            counts[relative] = components
    return counts


def _wait_for_cli_project_closed(project_file: Path, timeout_seconds: float = 30.0) -> None:
    """Wait until the owned CLI session releases the archived project file."""
    expected = str(project_file.resolve()).replace("/", "\\").lower()
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        alive = [
            item for item in _cli_sessions()
            if item.get("status") == "alive"
            and item.get("origin") == "cli"
            and str(item.get("path") or "").replace("/", "\\").lower() == expected
        ]
        if not alive:
            return
        time.sleep(0.5)
    raise BridgeError(f"owned CLI project session did not close: {project_file}")


def _archive_staging_project(project_file: Path, destination: Path, persistence: dict[str, Any]) -> dict[str, Any]:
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
    with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
        candidate = Path(temporary) / "candidate"
        previous = Path(temporary) / "previous"
        shutil.copytree(source_dir, candidate)
        project_name = json.loads((candidate / project_file.name).read_text(encoding="utf-8"))["name"]
        if project_name != persistence["projectName"]:
            raise ValueError("archived project name differs from the saved project")
        record_counts = _document_counts(candidate, persistence)
        checks = _validate_source_formats(candidate)
        if (destination / "README.md").is_file():
            shutil.copy2(destination / "README.md", candidate / "README.md")
        if destination.exists():
            destination.rename(previous)
        try:
            candidate.rename(destination)
        except OSError:
            if previous.exists():
                previous.rename(destination)
            raise
    return {"source": str(source_dir), "destination": str(destination), "projectUuid": persistence["projectUuid"],
            "fileCount": len(checks), "recordCounts": record_counts, "formatValidation": checks}


def _validate_source_formats(root: Path) -> list[dict[str, Any]]:
    checks = []
    files = sorted(path for path in root.rglob("*") if path.suffix.lower() in {".esch2", ".epcb2"})
    for source in files:
        completed = subprocess.run([str(CLI_PATH), "format", "validate", "--file", str(source), "--lenient", "true"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False)
        try:
            envelope = json.loads(completed.stdout)
        except json.JSONDecodeError:
            envelope = {"ok": False, "parseError": "stdout is not JSON", "stdout": completed.stdout[-500:]}
        value = envelope.get("value") if isinstance(envelope, dict) else None
        checks.append({"file": source.relative_to(root).as_posix(), "exitCode": completed.returncode, "ok": envelope.get("ok") is True, "valueOk": isinstance(value, dict) and value.get("ok") is True, "error": envelope.get("error"), "response": envelope})
    if not all(item["ok"] and item["valueOk"] and item["exitCode"] == 0 for item in checks):
        raise ValueError("archived project format validation failed")
    return checks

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
    route_deadline = time.monotonic() + 15 * 60
    while time.monotonic() < route_deadline:
        routed = _wait(session, spec, "pcb_route_poll", project_uuid, incremental_from=eda_baseline if eda_baseline else None, job_id=job_id)
        if routed.get("routing", {}).get("success"):
            break
        state = (routed.get("jobStatus") or {}).get("state")
        if state in {"failed", "canceled"}:
            raise BridgeError(f"auto-routing failed: {routed}")
        time.sleep(2)
    if not routed.get("routing", {}).get("success"):
        raise BridgeError(f"auto-routing timed out: {routed.get('jobStatus')}")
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
        "projectUuid": routed["board"]["parentProjectUuid"],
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
        _close_owned_project(project_file)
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
    _clear_output_artifacts(output)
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
                report["persistence"] = _persist_staging_documents(session, project_uuid, project_file)
            finally:
                _close_owned_project(project_file)
                _wait_for_cli_project_closed(project_file)
            saved_boards = {b["board"]: b for b in report["persistence"]["boards"]}
            for name, _ in cases:
                case = report["cases"][name]["eda"]
                saved = saved_boards["Board2" if name == "case_3_door_and_panic_care" else "Board1"]
                verification = json.loads((output / name / "pcb-verification.json").read_text(encoding="utf-8"))
                if (case["projectUuid"] != project_uuid or verification["projectUuid"] != project_uuid
                        or case["board"]["pcbUuid"] != saved["pcbUuid"]
                        or verification["board"]["pcb"]["uuid"] != saved["pcbUuid"]
                        or verification["board"]["schematic"]["page"][0]["uuid"] != saved["schematicUuid"]):
                    raise BridgeError(f"{name} documents do not belong to this staging run")
            report["projectUuid"] = project_uuid
            if any(item.get("eda", {}).get("status") != "pass" for key, item in report["cases"].items() if key != "case_4_high_risk_request"):
                raise BridgeError("real cases failed; archive and cleanup prohibited")
            if args.archive_project_dir:
                report["archive"] = _archive_staging_project(project_file, Path(args.archive_project_dir), report["persistence"])
            if args.cleanup_temp_project:
                cleanup = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(Path("tools/eda_boundary/cleanup-temp-projects.ps1").resolve()), "-Execute"], capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
                report["cleanup"] = {"exitCode": cleanup.returncode, "stdout": cleanup.stdout[-4000:], "stderr": cleanup.stderr[-1000:]}
                if cleanup.returncode:
                    raise BridgeError("temporary project cleanup failed")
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
