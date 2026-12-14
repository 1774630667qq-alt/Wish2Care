"""Check folder-style EasyEDA profiles against actual typed document definitions."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
from typing import Any

if __package__:
    from .native_records import effective_records, stream
else:
    from native_records import effective_records, stream

TYPES = {".esch2": ("sheets", "SCH_PAGE"), ".ecfg": ("schematics", "SCH"),
         ".epcb2": ("pcbs", "PCB"), ".epan2": ("panels", "PANEL")}
UUID = re.compile(r"^[0-9a-f]{16,64}$", re.I)
SCHEMA = "wish2care.eprj3-closure/v2"


def validate_bundle(root: str | Path) -> dict[str, Any]:
    root = Path(root)
    projects = list(root.glob("*.eprj3"))
    if len(projects) != 1:
        return {"schema": SCHEMA, "ok": False, "error": f"expected one .eprj3, found {len(projects)}"}
    project = projects[0]
    try:
        tree = json.loads(project.read_text(encoding="utf-8-sig"))
        profile = tree["profile"]
        if not isinstance(profile, dict):
            raise ValueError("expected profile map")
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return {"schema": SCHEMA, "ok": False, "error": str(exc)}
    problems, files = [], []
    definitions = defaultdict(list)
    devices: set[str] = set()
    expected: dict[str, str] = {}
    boards = profile.get("boards", {})
    if not isinstance(boards, dict) or not boards:
        problems.append("missing board registry")
        boards = {}
    for section in ["boards", "schematics", "sheets", "pcbs", "panels"]:
        entries = profile.get(section, {})
        if not isinstance(entries, dict):
            problems.append(f"malformed profile.{section}")
            continue
        for ident, entry in entries.items():
            if not isinstance(entry, dict) or ident != entry.get("uuid") or not UUID.fullmatch(ident):
                problems.append(f"invalid index: {section}/{ident}")
                continue
            if section == "boards":
                continue
            if ident in expected or ident in boards:
                problems.append(f"duplicate index {ident}")
            expected[ident] = section
            if section in {"schematics", "pcbs"} and entry.get("board") not in boards:
                problems.append(f"{section}/{ident}: unknown board")
            if section == "sheets" and entry.get("schematic_uuid") not in profile.get("schematics", {}):
                problems.append(f"{section}/{ident}: unknown schematic")
    for path in sorted(p for p in root.rglob("*") if p.suffix.lower() in TYPES):
        rel = path.relative_to(root).as_posix()
        section, kind = TYPES[path.suffix.lower()]
        try:
            if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
                raise ValueError("file outside project")
            rows = effective_records(path, kind)
            heads = [v for h, v in rows if h["type"] == "DOCHEAD"]
            metas = [v for h, v in rows if h["type"] == "META"]
            if len(heads) != 1 or len(metas) != 1:
                raise ValueError("expected one active DOCHEAD and META")
            ident, meta = heads[0]["uuid"], metas[0]
            if kind == "SCH_PAGE":
                devices.update(v["uuid"] for h, v in stream(path) if h["type"] == "DOCHEAD"
                               and v and v.get("docType") == "DEVICE" and v.get("uuid"))
            files.append({"path": rel, "docType": kind, "uuid": ident, "title": meta.get("title"),
                          "has_canvas": any(h["type"] == "CANVAS" for h, _ in rows)})
            if not isinstance(ident, str) or not UUID.fullmatch(ident):
                raise ValueError(f"invalid {kind} UUID {ident}")
            definitions[ident].append(rel)
            if expected.get(ident) != section:
                raise ValueError(f"undeclared {kind} UUID {ident}")
            spec = profile[section][ident]
            if meta.get("title") != spec.get("title", spec.get("name")) or path.stem != meta.get("title"):
                problems.append(f"{rel}: title, filename and profile do not match")
            if kind in {"PCB", "SCH"} and meta.get("board") != spec["board"]:
                problems.append(f"{rel}: board mismatch")
            if kind == "SCH_PAGE":
                parent = spec["schematic_uuid"]
                if meta.get("schematic") != parent or path.parent.name != profile["schematics"][parent]["name"]:
                    problems.append(f"{rel}: schematic mismatch")
                if meta.get("zIndex") != spec.get("zIndex"):
                    problems.append(f"{rel}: zIndex mismatch")
        except (OSError, ValueError, TypeError, KeyError) as exc:
            problems.append(f"{rel}: {exc}")
    # default_sheet points to the embedded drawing-frame DEVICE, not a SCH_PAGE.
    default = tree.get("default_sheet")
    if default and default not in devices:
        problems.append(f"default_sheet is not an embedded DEVICE: {default}")
    missing = sorted(set(expected) - definitions.keys())
    duplicates = {ident: refs for ident, refs in definitions.items() if len(refs) > 1}
    return {"schema": SCHEMA, "ok": bool(files and expected and not (missing or duplicates or problems)),
            "project": project.name, "referenced_uuid_count": len(expected),
            "present_uuid_count": len(definitions), "missing_uuids": missing,
            "duplicate_uuids": duplicates, "errors": problems, "files": files}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = validate_bundle(args.root)
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
