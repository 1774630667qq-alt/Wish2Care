"""Validate that a folder-style EasyEDA project is closed over its source UUIDs."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


UUID_RE = re.compile(r"^[0-9a-f]{16,64}$", re.I)


def _source_uuids(path: Path) -> set[str]:
    values: set[str] = set()
    text = path.read_text(encoding="utf-8", errors="replace")
    for match in re.finditer(r'"(?:uuid|parentSchematicUuid|schematic_uuid|board|parentBoardName)"\s*:\s*"([0-9a-f]{16,64})"', text, re.I):
        values.add(match.group(1).lower())
    for line in text.splitlines()[:4]:
        try:
            left, right = line.split("||", 1)
            for raw in (left, right):
                obj = json.loads(raw.rstrip("|").strip())
                if isinstance(obj, dict) and UUID_RE.match(str(obj.get("uuid", ""))):
                    values.add(str(obj["uuid"]).lower())
        except (ValueError, json.JSONDecodeError):
            continue
    return values


def validate_bundle(root: str | Path) -> dict[str, Any]:
    root = Path(root)
    projects = list(root.glob("*.eprj3"))
    if len(projects) != 1:
        return {"schema": "wish2care.eprj3-closure/v1", "ok": False, "error": f"expected one .eprj3, found {len(projects)}", "root": str(root)}
    project = projects[0]
    try:
        tree = json.loads(project.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"schema": "wish2care.eprj3-closure/v1", "ok": False, "error": str(exc), "root": str(root)}
    referenced: set[str] = set()
    for key in ("profile", "boards", "default_sheet"):
        value = tree.get(key)
        blob = json.dumps(value, ensure_ascii=False) if value is not None else ""
        referenced.update(match.group(0).lower() for match in re.finditer(r"[0-9a-f]{16,64}", blob, re.I))
    for key in ("owner_uuid", "creator_uuid", "modifier_uuid"):
        referenced.discard(str(tree.get(key, "")).lower())
    files = [path for path in root.rglob("*") if path.suffix.lower() in {".esch2", ".epcb2", ".epan2", ".ecfg"}]
    present: set[str] = set()
    file_records = []
    for path in files:
        uuids = sorted(_source_uuids(path))
        present.update(uuids)
        file_records.append({"path": str(path.relative_to(root)), "uuids": uuids, "non_empty": path.stat().st_size > 0})
    missing = sorted(uuid for uuid in referenced if uuid not in present and uuid != str(tree.get("default_sheet", "")).lower())
    report = {"schema": "wish2care.eprj3-closure/v1", "ok": not missing and bool(files), "project": str(project), "referenced_uuid_count": len(referenced), "present_uuid_count": len(present), "missing_uuids": missing, "files": file_records}
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = validate_bundle(args.root)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
