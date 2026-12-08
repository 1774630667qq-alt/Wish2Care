"""Promote the audited disposable Staging archive into the formal project.

The command is read-only by default. The explicit human-approval flag is the
only path that writes ``designs/care_node_mini``.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
SOURCE_DEFAULT = ROOT / "designs" / "staging" / "care_node_mini_e2e"
DESTINATION_DEFAULT = ROOT / "designs" / "care_node_mini"
REPORT_DEFAULT = ROOT / "artifacts" / "eda_boundary_probe" / "023-f2-formal-promotion"
CLI_PATH = Path(r"E:\lceda-pro\lceda-pro.exe")
EXPECTED_COUNTS = {"Board1": 31, "Board2": 24}


def _index_file(root: Path) -> Path:
    files = sorted(root.glob("*.eprj3"))
    if len(files) != 1:
        raise ValueError(f"expected one .eprj3 index in {root}, found {len(files)}")
    return files[0]


def _profile_persistence(root: Path) -> dict[str, Any]:
    index_path = _index_file(root)
    index = json.loads(index_path.read_text(encoding="utf-8"))
    profile = index.get("profile", {})
    boards = profile.get("boards", {})
    schematics = profile.get("schematics", {})
    sheets = profile.get("sheets", {})
    pcbs = profile.get("pcbs", {})
    saved = []
    for board in boards.values():
        board_name = board.get("title")
        if board_name not in EXPECTED_COUNTS:
            continue
        board_uuid = board.get("uuid")
        schematic = next((item for item in schematics.values() if item.get("board") == board_uuid), None)
        page = next((item for item in sheets.values() if item.get("schematic_uuid") == (schematic or {}).get("uuid")), None)
        pcb = next((item for item in pcbs.values() if item.get("board") == board_uuid), None)
        if not schematic or not page or not pcb:
            raise ValueError(f"incomplete profile for {board_name}")
        saved.append({"board": board_name, "schematicUuid": page["uuid"], "pcbUuid": pcb["uuid"]})
    if {item["board"] for item in saved} != set(EXPECTED_COUNTS):
        raise ValueError("formal promotion requires Board1 and Board2")
    return {"projectName": index.get("name"), "boards": saved}


def _document_counts(root: Path, persistence: dict[str, Any]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for board in persistence["boards"]:
        number = board["board"].removeprefix("Board")
        for relative, doc_type, uuid in (
            (f"pcb/PCB{number}.epcb2", "PCB", board["pcbUuid"]),
            (f"sch/Schematic{number}/P1.esch2", "SCH_PAGE", board["schematicUuid"]),
        ):
            path = root / relative
            active = found = False
            components = 0
            with path.open(encoding="utf-8") as stream:
                for line in stream:
                    header, payload = line.rstrip("\r\n").split("||", 1)
                    kind = json.loads(header)["type"]
                    if kind == "DOCHEAD":
                        document = json.loads(payload.removesuffix("|"))
                        active = document.get("docType") == doc_type
                        if active:
                            if found or document.get("uuid") != uuid:
                                raise ValueError(f"mismatched main document in {relative}")
                            found = True
                    elif active and kind == "COMPONENT":
                        components += 1
            expected = EXPECTED_COUNTS[board["board"]] if doc_type == "PCB" else 1
            if components < expected:
                raise ValueError(f"{relative} contains {components} main-document components")
            counts[relative] = components
    return counts


def _validate_formats(root: Path) -> list[dict[str, Any]]:
    checks = []
    files = sorted(path for path in root.rglob("*") if path.suffix.lower() in {".esch2", ".epcb2"})
    if len(files) != 4:
        raise ValueError(f"formal promotion requires four source files, found {len(files)}")
    for source in files:
        completed = subprocess.run(
            [str(CLI_PATH), "format", "validate", "--file", str(source), "--lenient", "true"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )
        try:
            envelope = json.loads(completed.stdout)
        except json.JSONDecodeError:
            envelope = {"ok": False, "value": {"ok": False}, "stdout": completed.stdout[-500:]}
        value = envelope.get("value") if isinstance(envelope, dict) else None
        item = {
            "file": source.relative_to(root).as_posix(),
            "exitCode": completed.returncode,
            "ok": envelope.get("ok") is True,
            "valueOk": isinstance(value, dict) and value.get("ok") is True,
            "error": envelope.get("error"),
        }
        checks.append(item)
    if not all(item["exitCode"] == 0 and item["ok"] and item["valueOk"] for item in checks):
        raise ValueError("formal promotion format validation failed")
    return checks


def _manifest(root: Path) -> dict[str, Any]:
    files = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            files[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"algorithm": "SHA-256", "files": files}


def _formal_readme() -> str:
    return """# CareNode-Mini 正式工程\n\n这是通过 014 独立审核和人工门禁 A 晋升的正式嘉立创EDA工程。\n\n- 工程索引：`CareNode-Mini.eprj3`\n- 板框：60 x 40 mm\n- Board1：Case 1 夜间照护与 Case 2 水浸增量结果，PCB1 主文档 31 个器件\n- Board2：Case 3 门磁与紧急按钮结果，PCB2 主文档 24 个器件\n- 正式工程来源：`designs/staging/care_node_mini_e2e/`\n- 原始验证报告：`artifacts/eda_boundary_probe/022-n1-verified-staging/e2e-report.json`\n\n高危执行器仍由 Wish2Care Guard 阻断。该工程用于赛事展示和低压原型评审，不代表医疗、消防或家用电气认证。\n"""


def promote(*, source: Path = SOURCE_DEFAULT, destination: Path = DESTINATION_DEFAULT, report_dir: Path = REPORT_DEFAULT, confirm_human_approval: bool = False) -> dict[str, Any]:
    source = source.resolve()
    destination = destination.resolve()
    if source != SOURCE_DEFAULT.resolve() or destination != DESTINATION_DEFAULT.resolve():
        raise ValueError("promotion paths must remain the audited staging and formal project paths")
    if not source.is_dir():
        raise ValueError(f"staging source does not exist: {source}")
    persistence = _profile_persistence(source)
    source_counts = _document_counts(source, persistence)
    source_formats = _validate_formats(source)
    result: dict[str, Any] = {
        "schema": "wish2care.formal-promotion/v1",
        "status": "approval_required" if not confirm_human_approval else "validated",
        "source": str(source),
        "destination": str(destination),
        "sourceProjectName": persistence["projectName"],
        "targetProjectName": "CareNode-Mini",
        "sourceRecordCounts": source_counts,
        "sourceFormatValidation": source_formats,
        "humanApprovalFlag": confirm_human_approval,
    }
    if not confirm_human_approval:
        return result
    report_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(destination.parent)) as temporary:
        candidate = Path(temporary) / "CareNode-Mini"
        shutil.copytree(source, candidate)
        index_path = _index_file(candidate)
        index = json.loads(index_path.read_text(encoding="utf-8"))
        index["name"] = "CareNode-Mini"
        index_path.unlink()
        (candidate / "CareNode-Mini.eprj3").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (candidate / "README.md").write_text(_formal_readme(), encoding="utf-8")
        if destination.exists():
            shutil.rmtree(destination)
        candidate.rename(destination)
    promoted = _profile_persistence(destination)
    result["projectRecordCounts"] = _document_counts(destination, promoted)
    result["formatValidation"] = _validate_formats(destination)
    if result["projectRecordCounts"].get("pcb/PCB1.epcb2") != 31 or result["projectRecordCounts"].get("pcb/PCB2.epcb2") != 24:
        raise ValueError("formal promotion component counts do not match the audited boards")
    manifest = _manifest(destination)
    manifest_path = report_dir / "sha256-manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    result["manifest"] = str(manifest_path)
    result["fileCount"] = len(manifest["files"])
    (report_dir / "promotion-report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Promote the audited Wish2Care Staging archive")
    parser.add_argument("--confirm-human-approval", action="store_true")
    args = parser.parse_args()
    try:
        result = promote(confirm_human_approval=args.confirm_human_approval)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(json.dumps({"status": "blocked", "error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

