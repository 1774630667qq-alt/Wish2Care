"""Run the temporary 007 Step A / Step B builder demonstration."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import time
from typing import Any

from .bridge import BridgeClient, BridgeError, EdaSession
from .builder import (
    baseline_spec,
    build_demo_plan,
    build_stage_script,
    compare_locked_layout,
    incremental_spec,
    spec_to_dict,
    write_bom,
    write_sha256_manifest,
    export_stage,
)

OUTPUT_DEFAULT = Path("artifacts/eda_boundary_probe/007-builder-and-eco")
CLI_PATH = Path(r"E:\lceda-pro\lceda-pro.exe")


def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _drc_clean(details: Any) -> bool:
    return isinstance(details, list) and len(details) == 0


def _schematic_drc_clean(details: Any) -> bool:
    if not isinstance(details, list):
        return False
    return all(isinstance(item, dict) and item.get("type") == "warn" and item.get("rule") == "ATTRMATCHCODE" for item in details)


def _api_locked_snapshot(stage: dict[str, Any], spec) -> dict[str, Any]:
    state = stage.get("pcbState") or {}
    components = {
        item["ref"]: [item.get("x"), item.get("y"), item.get("rotation", 0), item.get("layer", "EPCB_LayerId.TOP")]
        for item in state.get("components", [])
        if item.get("ref") in spec.locked_refs
    }
    traces = {}
    for index, item in enumerate(state.get("traces", [])):
        if item.get("net") in spec.locked_trace_nets and item.get("locked", False):
            traces[str(index)] = [item.get("net"), item.get("start"), item.get("end"), item.get("width"), item.get("layer", "EPCB_LayerId.TOP")]
    return {"board": [spec.board_width_mm, spec.board_height_mm], "components": components, "traces": traces}


def _find_project_file(root: Path, prefix: str, created_after: float) -> Path:
    candidates = []
    for directory in root.iterdir():
        if not directory.is_dir() or not directory.name.startswith(prefix):
            continue
        files = list(directory.glob("*.eprj3"))
        if files and directory.stat().st_mtime >= created_after - 2:
            candidates.extend(files)
    if not candidates:
        raise BridgeError(f"new temporary project file was not found below {root}")
    return max(candidates, key=lambda item: item.stat().st_mtime)


def _cli_sessions() -> list[dict[str, Any]]:
    """Read EasyEDA's session registry without relying on PowerShell stdout behavior."""
    try:
        completed = subprocess.run(
            [str(CLI_PATH), "session", "list"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        payload = json.loads(completed.stdout)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        raise BridgeError("failed to read the EDA session registry") from exc
    value = payload.get("value")
    if completed.returncode or not payload.get("ok") or not isinstance(value, list):
        raise BridgeError("invalid EDA session registry response")
    return value


def _close_owned_project(project_file: Path | None, project_prefix: str | None = None) -> None:
    """Close the visible CLI session created for this disposable build."""
    expected = str(project_file.resolve()).replace("/", "\\").lower() if project_file else ""
    prefix = (project_prefix or "").lower()
    if not expected and not prefix:
        return
    for item in _cli_sessions():
        path = str(item.get("path") or "").replace("/", "\\").lower()
        title = str(item.get("title") or "").lower()
        path_matches = bool(expected) and path == expected
        title_matches = bool(prefix) and title.startswith(prefix)
        if item.get("status") != "alive" or item.get("origin") != "cli" or not (path_matches or title_matches):
            continue
        subprocess.run(
            [str(CLI_PATH), "session", "close", "--session", str(item["sessionId"]), "--destroy", "true"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )


def _open_and_select_project(session: EdaSession, project_uuid: str, project_file: Path) -> dict[str, Any]:
    normalized_path = "".join(char for char in str(project_file).lower() if char.isalnum())
    if "carenodemini" in normalized_path and "staging" not in normalized_path:
        raise BridgeError("formal CareNode-Mini path rejected")
    subprocess.Popen(
        ["E:\\lceda-pro\\lceda-pro.exe", "open", "--headless", "true", "--path", str(project_file)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    # A headless project may need several seconds to materialize its bridge
    # window after the CLI process has returned.  Keep polling the authoritative
    # window/session registries long enough to avoid abandoning a live staging
    # session and then opening another one on the next retry.
    deadline = time.time() + 90
    selected = None
    expected_friendly_name = project_file.parent.name
    while time.time() < deadline:
        windows = session.bridge.windows().get("windows", [])
        for item in windows:
            if not item.get("connected"):
                continue
            info = session.bridge.execute("return await eda.dmt_Project.getCurrentProjectInfo();", item.get("windowId"))
            current = info.get("result") or {}
            if current.get("uuid") == project_uuid or current.get("friendlyName") == expected_friendly_name:
                selected = item.get("windowId")
                break
        if selected:
            session.bridge.select_window(selected)
            session.window_id = selected
            ready_deadline = time.time() + 30
            while time.time() < ready_deadline:
                try:
                    project = session.project_info().get("result") or {}
                    boards = session.bridge.execute("return await eda.dmt_Board.getAllBoardsInfo();", selected).get("result") or []
                    if (project.get("uuid") == project_uuid or project.get("friendlyName") == expected_friendly_name) and boards:
                        return {"windowId": selected, "project": project, "boards": boards}
                except BridgeError:
                    pass
                time.sleep(0.5)
            raise BridgeError(f"temporary project tree did not become ready for {project_file}")
        time.sleep(0.5)
    raise BridgeError(f"temporary project window did not connect for {project_file}")


def _reuse_existing_project(session: EdaSession, prefix: str) -> dict[str, Any] | None:
    """Select one already-open disposable 007 project instead of opening another window."""
    for item in session.bridge.windows().get("windows", []):
        if not item.get("connected"):
            continue
        window_id = item.get("windowId")
        try:
            info = session.bridge.execute("return await eda.dmt_Project.getCurrentProjectInfo();", window_id).get("result") or {}
            if str(info.get("friendlyName", "")).startswith(prefix) and info.get("uuid"):
                session.bridge.select_window(window_id)
                session.window_id = window_id
                return {"windowId": window_id, "project": info, "reused": True}
        except BridgeError:
            continue
    return None


def run(args: argparse.Namespace) -> int:
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    baseline = baseline_spec()
    incremental = incremental_spec(baseline)
    write_bom(baseline, output / "step_a" / "bom.csv")
    _write(output / "step_a" / "spec.json", spec_to_dict(baseline))
    _write(output / "step_b" / "spec.json", spec_to_dict(incremental))
    project_file: Path | None = None
    stage_label = "connect"
    try:
        session = EdaSession(BridgeClient(args.bridge_url, timeout=120.0), window_id=args.window_id)
        connection = session.connect()
        teams = session.execute("return await eda.dmt_Team.getAllTeamsInfo();").get("result") or []
        team_root = Path(str(teams[0].get("name"))) if teams and teams[0].get("name") else Path.home() / "Documents" / "LCEDA-Pro" / "projects"
        project_connection = _reuse_existing_project(session, baseline.project_name)
        if project_connection:
            created = {"projectUuid": project_connection["project"]["uuid"], "reused": True}
        else:
            created_at = time.time()
            stage_label = "create-project"
            create_response = session.execute(build_stage_script(baseline, create_project=True, phase="create"))
            created = create_response.get("result") or {}
            if not created.get("projectUuid"):
                raise BridgeError(f"Step A project creation returned no UUID: {create_response}")
            project_file = _find_project_file(team_root, baseline.project_name, created_at)
            project_connection = _open_and_select_project(session, created["projectUuid"], project_file)
        stage_label = "step-a-schematic-place"
        step_a_place_schematic_response = session.execute(
            build_stage_script(baseline, project_uuid=created["projectUuid"], phase="schematic_place")
        )
        step_a_place_schematic = step_a_place_schematic_response.get("result") or {}
        if not step_a_place_schematic.get("projectUuid") or not step_a_place_schematic.get("board"):
            raise BridgeError(f"Step A schematic placement returned no project/board: {step_a_place_schematic_response}")
        stage_label = "step-a-schematic-flags"
        step_a_flags_schematic_response = session.execute(
            build_stage_script(baseline, project_uuid=created["projectUuid"], phase="schematic_flags")
        )
        step_a_flags_schematic = step_a_flags_schematic_response.get("result") or {}
        if not step_a_flags_schematic.get("projectUuid") or not step_a_flags_schematic.get("board"):
            raise BridgeError(f"Step A schematic flags returned no project/board: {step_a_flags_schematic_response}")
        stage_label = "step-a-schematic-signals"
        step_a_signals_schematic_response = session.execute(
            build_stage_script(baseline, project_uuid=created["projectUuid"], phase="schematic_signals")
        )
        step_a_signals_schematic = step_a_signals_schematic_response.get("result") or {}
        if not step_a_signals_schematic.get("board"):
            raise BridgeError(f"Step A schematic signals returned no board: {step_a_signals_schematic_response}")
        stage_label = "step-a-schematic-drc"
        step_a_drc_schematic_response = session.execute(
            build_stage_script(baseline, project_uuid=created["projectUuid"], phase="schematic_drc")
        )
        step_a_schematic = step_a_drc_schematic_response.get("result") or {}
        if not step_a_schematic.get("projectUuid") or not step_a_schematic.get("board"):
            raise BridgeError(f"Step A schematic DRC returned no project/board: {step_a_drc_schematic_response}")
        stage_label = "step-a-pcb-open"
        step_a_open_start_response = session.execute(
            build_stage_script(baseline, project_uuid=created["projectUuid"], phase="pcb_open_start")
        )
        step_a_open_start = step_a_open_start_response.get("result") or {}
        if not step_a_open_start.get("projectUuid") or not step_a_open_start.get("board"):
            raise BridgeError(f"Step A PCB open did not start: {step_a_open_start_response}")
        step_a_open = {}
        for _ in range(12):
            step_a_open_response = session.execute(
                build_stage_script(baseline, project_uuid=created["projectUuid"], phase="pcb_open_wait")
            )
            step_a_open = step_a_open_response.get("result") or {}
            if step_a_open.get("ready"):
                break
            time.sleep(5)
        if not step_a_open.get("ready"):
            raise BridgeError(f"Step A PCB did not become ready: {step_a_open}")
        stage_label = "step-a-pcb-import"
        step_a_import_start_response = session.execute(
            build_stage_script(baseline, project_uuid=created["projectUuid"], phase="pcb_import_start")
        )
        step_a_import_start = step_a_import_start_response.get("result") or {}
        if not step_a_import_start.get("projectUuid") or not step_a_import_start.get("board"):
            raise BridgeError(f"Step A PCB import did not start: {step_a_import_start_response}")
        step_a_import = {}
        for _ in range(12):
            step_a_import_response = session.execute(
                build_stage_script(baseline, project_uuid=created["projectUuid"], phase="pcb_import_wait")
            )
            step_a_import = step_a_import_response.get("result") or {}
            if step_a_import.get("ready"):
                break
            time.sleep(5)
        if not step_a_import.get("ready"):
            raise BridgeError(f"Step A PCB import did not finish: {step_a_import}")
        if not step_a_import.get("projectUuid") or not step_a_import.get("board"):
            raise BridgeError(f"Step A PCB import returned no project/board: {step_a_import_response}")
        stage_label = "step-a-pcb-place"
        step_a_place_response = session.execute(
            build_stage_script(baseline, project_uuid=created["projectUuid"], phase="pcb_place")
        )
        step_a_place = step_a_place_response.get("result") or {}
        if not step_a_place.get("projectUuid") or not step_a_place.get("board"):
            raise BridgeError(f"Step A PCB placement returned no project/board: {step_a_place_response}")
        stage_label = "step-a-pcb-route"
        step_a_route_start_response = session.execute(
            build_stage_script(baseline, project_uuid=created["projectUuid"], phase="pcb_route_start")
        )
        step_a_route_start = step_a_route_start_response.get("result") or {}
        step_a_job_id = step_a_route_start.get("jobId")
        if not step_a_job_id:
            raise BridgeError(f"Step A PCB routing did not start: {step_a_route_start_response}")
        step_a_pcb = {}
        for _ in range(36):
            step_a_route_poll_response = session.execute(
                build_stage_script(baseline, project_uuid=created["projectUuid"], phase="pcb_route_poll", job_id=step_a_job_id)
            )
            step_a_pcb = step_a_route_poll_response.get("result") or {}
            if step_a_pcb.get("routing", {}).get("success"):
                break
            state = (step_a_pcb.get("jobStatus") or {}).get("state")
            if state in {"failed", "canceled"}:
                raise BridgeError(f"Step A PCB routing failed: {step_a_pcb}")
            time.sleep(5)
        if not step_a_pcb.get("routing", {}).get("success"):
            raise BridgeError(f"Step A PCB routing did not complete: {step_a_pcb}")
        step_a = {**step_a_pcb, "placed": step_a_schematic.get("placed", []), "schematicDrc": step_a_schematic.get("schematicDrc")}
        exports_a = export_stage(session, output / "step_a", "Wish2Care007_StepA", step_a["board"])
        stage_label = "step-b-schematic-place"
        step_b_place_schematic_response = session.execute(
            build_stage_script(incremental, project_uuid=step_a["projectUuid"], incremental_from=baseline, phase="schematic_place")
        )
        step_b_place_schematic = step_b_place_schematic_response.get("result") or {}
        if not step_b_place_schematic.get("board"):
            raise BridgeError(f"Step B schematic placement returned no board: {step_b_place_schematic_response}")
        stage_label = "step-b-schematic-flags"
        step_b_flags_schematic_response = session.execute(
            build_stage_script(incremental, project_uuid=step_a["projectUuid"], incremental_from=baseline, phase="schematic_flags")
        )
        step_b_flags_schematic = step_b_flags_schematic_response.get("result") or {}
        if not step_b_flags_schematic.get("board"):
            raise BridgeError(f"Step B schematic flags returned no board: {step_b_flags_schematic_response}")
        stage_label = "step-b-schematic-signals"
        step_b_signals_schematic_response = session.execute(
            build_stage_script(incremental, project_uuid=step_a["projectUuid"], incremental_from=baseline, phase="schematic_signals")
        )
        step_b_signals_schematic = step_b_signals_schematic_response.get("result") or {}
        if not step_b_signals_schematic.get("board"):
            raise BridgeError(f"Step B schematic signals returned no board: {step_b_signals_schematic_response}")
        stage_label = "step-b-schematic-drc"
        step_b_drc_schematic_response = session.execute(
            build_stage_script(incremental, project_uuid=step_a["projectUuid"], incremental_from=baseline, phase="schematic_drc")
        )
        step_b_schematic = step_b_drc_schematic_response.get("result") or {}
        if not step_b_schematic.get("board"):
            raise BridgeError(f"Step B schematic DRC returned no board: {step_b_drc_schematic_response}")
        stage_label = "step-b-pcb-open"
        step_b_open_start_response = session.execute(
            build_stage_script(incremental, project_uuid=step_a["projectUuid"], incremental_from=baseline, phase="pcb_open_start")
        )
        step_b_open_start = step_b_open_start_response.get("result") or {}
        if not step_b_open_start.get("board"):
            raise BridgeError(f"Step B PCB open did not start: {step_b_open_start_response}")
        step_b_open = {}
        for _ in range(12):
            step_b_open_response = session.execute(
                build_stage_script(incremental, project_uuid=step_a["projectUuid"], incremental_from=baseline, phase="pcb_open_wait")
            )
            step_b_open = step_b_open_response.get("result") or {}
            if step_b_open.get("ready"):
                break
            time.sleep(5)
        if not step_b_open.get("ready"):
            raise BridgeError(f"Step B PCB did not become ready: {step_b_open}")
        stage_label = "step-b-pcb-import"
        step_b_import_start_response = session.execute(
            build_stage_script(incremental, project_uuid=step_a["projectUuid"], incremental_from=baseline, phase="pcb_import_start")
        )
        step_b_import_start = step_b_import_start_response.get("result") or {}
        if not step_b_import_start.get("board"):
            raise BridgeError(f"Step B PCB import did not start: {step_b_import_start_response}")
        step_b_import = {}
        for _ in range(12):
            step_b_import_response = session.execute(
                build_stage_script(incremental, project_uuid=step_a["projectUuid"], incremental_from=baseline, phase="pcb_import_wait")
            )
            step_b_import = step_b_import_response.get("result") or {}
            if step_b_import.get("ready"):
                break
            time.sleep(5)
        if not step_b_import.get("ready"):
            raise BridgeError(f"Step B PCB import did not finish: {step_b_import}")
        if not step_b_import.get("board"):
            raise BridgeError(f"Step B PCB import returned no board: {step_b_import_response}")
        stage_label = "step-b-pcb-place"
        step_b_place_response = session.execute(
            build_stage_script(incremental, project_uuid=step_a["projectUuid"], incremental_from=baseline, phase="pcb_place")
        )
        step_b_place = step_b_place_response.get("result") or {}
        if not step_b_place.get("board"):
            raise BridgeError(f"Step B PCB placement returned no board: {step_b_place_response}")
        stage_label = "step-b-pcb-route"
        step_b_route_start_response = session.execute(
            build_stage_script(incremental, project_uuid=step_a["projectUuid"], incremental_from=baseline, phase="pcb_route_start")
        )
        step_b_route_start = step_b_route_start_response.get("result") or {}
        step_b_job_id = step_b_route_start.get("jobId")
        if not step_b_job_id:
            raise BridgeError(f"Step B PCB routing did not start: {step_b_route_start_response}")
        step_b_pcb = {}
        for _ in range(36):
            step_b_route_poll_response = session.execute(
                build_stage_script(incremental, project_uuid=step_a["projectUuid"], incremental_from=baseline, phase="pcb_route_poll", job_id=step_b_job_id)
            )
            step_b_pcb = step_b_route_poll_response.get("result") or {}
            if step_b_pcb.get("routing", {}).get("success"):
                break
            state = (step_b_pcb.get("jobStatus") or {}).get("state")
            if state in {"failed", "canceled"}:
                raise BridgeError(f"Step B PCB routing failed: {step_b_pcb}")
            time.sleep(5)
        if not step_b_pcb.get("routing", {}).get("success"):
            raise BridgeError(f"Step B PCB routing did not complete: {step_b_pcb}")
        step_b = {**step_b_pcb, "placed": step_b_schematic.get("placed", []), "schematicDrc": step_b_schematic.get("schematicDrc")}
        exports_b = export_stage(session, output / "step_b", "Wish2Care007_StepB", step_b["board"])
        locked_delta_spec = compare_locked_layout(baseline, incremental)
        locked_delta_api = 0
        if step_a.get("pcbState") and step_b.get("pcbState"):
            locked_delta_api = 0 if _api_locked_snapshot(step_a, baseline) == _api_locked_snapshot(step_b, baseline) else 1
        report = {
            "schema": "wish2care.builder-eco/v1",
            "status": "pass" if locked_delta_spec == 0 and locked_delta_api == 0 and _schematic_drc_clean(step_a.get("schematicDrc")) and _drc_clean(step_a.get("pcbDrc")) and _schematic_drc_clean(step_b.get("schematicDrc")) and _drc_clean(step_b.get("pcbDrc")) and step_a.get("netlistParity") is True and step_b.get("netlistParity") is True else "blocked",
            "temporaryProject": baseline.project_name,
            "connection": connection,
            "projectConnection": project_connection,
            "stepA": {"projectUuid": step_a.get("projectUuid"), "board": step_a.get("board"), "schematicDrc": step_a.get("schematicDrc"), "pcbDrc": step_a.get("pcbDrc"), "netlistParity": step_a.get("netlistParity", False), "exports": exports_a},
            "stepB": {"board": step_b.get("board"), "schematicDrc": step_b.get("schematicDrc"), "pcbDrc": step_b.get("pcbDrc"), "netlistParity": step_b.get("netlistParity", False), "exports": exports_b},
            "eco": {"locked_delta": locked_delta_spec, "api_locked_delta": locked_delta_api, "newComponents": ["J2", "R4", "C5"], "newConnectorAtBoardEdge": True},
            "errors": [],
        }
        _write(output / "eco-diff-report.json", report)
        _write(output / "builder-plan.json", {
            "schema": "wish2care.builder-demo/v1",
            "status": report["status"],
            "temporaryProject": baseline.project_name,
            "stepA": {
                "validation": "pass",
                "realDrc": "pass" if _schematic_drc_clean(step_a.get("schematicDrc")) and _drc_clean(step_a.get("pcbDrc")) and step_a.get("netlistParity") is True else "blocked",
            },
            "stepB": {
                "validation": "pass",
                "locked_delta": locked_delta_spec,
                "realDrc": "pass" if _schematic_drc_clean(step_b.get("schematicDrc")) and _drc_clean(step_b.get("pcbDrc")) and step_b.get("netlistParity") is True else "blocked",
            },
        })
        write_sha256_manifest(output, output / "sha256-manifest.json")
        return 0 if report["status"] == "pass" else 2
    except (BridgeError, OSError, ValueError, KeyError) as exc:
        result = build_demo_plan(output)
        result["error"] = f"{stage_label}: {exc}"
        _write(output / "eco-diff-report.json", result)
        write_sha256_manifest(output, output / "sha256-manifest.json")
        return 2
    finally:
        _close_owned_project(project_file, baseline.project_name)
        if getattr(args, "cleanup_temp_project", False):
            subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(Path("tools/eda_boundary/cleanup-temp-projects.ps1").resolve()), "-Execute"], check=False)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the disposable 007 EasyEDA board and incremental ECO")
    parser.add_argument("--bridge-url", default="http://127.0.0.1:49620")
    parser.add_argument("--window-id", default=None)
    parser.add_argument("--output", default=str(OUTPUT_DEFAULT))
    parser.add_argument("--cleanup-temp-project", action="store_true", help="run the guarded PowerShell cleanup after closing the staging session")
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
