"""Fill EasyEDA source-format defaults omitted by the staging exporter."""
from __future__ import annotations

import json
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
STAGING = ROOT / "designs" / "staging" / "care_mesh_pro_v2"
BACKUP = Path(r"D:\Wish2Care_Toolchains\tmp\032-format-backup")


def normalize(path: Path) -> int:
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    changed = 0
    output: list[str] = []
    for line in lines:
        newline = "\n" if line.endswith("\n") else ""
        body = line[:-1] if newline else line
        if "||" not in body:
            output.append(line)
            continue
        left, right = body.split("||", 1)
        tail = ""
        if right.endswith("|"):
            right, tail = right[:-1], "|"
        try:
            header = json.loads(left)
            payload = json.loads(right)
        except json.JSONDecodeError:
            output.append(line)
            continue
        if not isinstance(header, dict) or not isinstance(payload, dict):
            output.append(line)
            continue
        before = dict(payload)
        kind = header.get("type")
        if kind == "CANVAS":
            payload.setdefault("snapXSize", 1)
            payload.setdefault("snapYSize", 1)
        elif kind == "PREFERENCE":
            payload.setdefault("preferenceConfig", None)
        elif kind == "PRIMITIVE" and "display" not in payload:
            payload["display"] = True
        elif kind == "TEXT":
            payload.setdefault("strikeout", False)
            payload.setdefault("underline", False)
            payload.setdefault("italic", False)
            payload.setdefault("locked", False)
            payload.setdefault("fontWeight", False)
            payload.setdefault("rotation", 0)
            payload.setdefault("color", "#16324F")
            payload.setdefault("fillColor", "#16324F")
            payload.setdefault("fontFamily", "Microsoft YaHei")
            payload.setdefault("fontSize", 12)
            payload.setdefault("align", "LEFT_TOP")
            payload.setdefault("zIndex", 1)
        elif kind == "RECT":
            payload.setdefault("locked", False)
            payload.setdefault("strokeStyle", "SOLID")
            payload.setdefault("fillStyle", "none")
            payload.setdefault("rotation", 0)
            payload.setdefault("yAxisDirection", "up")
        elif kind == "ATTR":
            defaults = {
                "keyVisible": False,
                "valueVisible": False,
                "rotation": 0,
                "color": None,
                "fillColor": None,
                "fontFamily": None,
                "fontSize": None,
                "strikeout": None,
                "underline": None,
                "italic": None,
                "fontWeight": None,
                "align": "LEFT_BOTTOM",
            }
            for key, value in defaults.items():
                payload.setdefault(key, value)
        if payload != before:
            changed += 1
            body = (
                json.dumps(header, ensure_ascii=False, separators=(",", ":"))
                + "||"
                + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
                + tail
            )
            line = body + newline
        output.append(line)
    if changed:
        path.write_text("".join(output), encoding="utf-8", newline="")
    return changed


def main() -> int:
    if not STAGING.is_dir():
        raise SystemExit(f"staging directory missing: {STAGING}")
    if BACKUP.exists():
        shutil.rmtree(BACKUP)
    shutil.copytree(STAGING, BACKUP)
    details = {}
    for path in sorted((*STAGING.rglob("*.epcb2"), *STAGING.rglob("*.esch2"), *STAGING.rglob("*.epan2"))):
        count = normalize(path)
        if count:
            details[str(path.relative_to(ROOT)).replace("\\", "/")] = count
    print(json.dumps({"backup": str(BACKUP), "files": len(details), "records": sum(details.values()), "details": details}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
