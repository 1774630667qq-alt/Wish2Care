"""Fill EasyEDA source-format defaults omitted by the staging exporter."""
from __future__ import annotations

import argparse
import json
import tempfile
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
STAGING = ROOT / "designs" / "staging" / "care_mesh_pro_v2"
BACKUPS = Path(r"D:\Wish2Care_Toolchains\tmp")


def fix_record_boundaries(data: bytes) -> tuple[bytes, list[int]]:
    """Add just a missing '|' before a record separator, never invent a payload.

    A native source can end in a bare payload, including HEAD|| (a removal).
    It must be terminated before appending any further record. Do not use
    rstrip('|'): that destroys the header/body separator on empty operations.
    A final bare record with no newline is valid and is preserved as-is.
    """
    out = bytearray()
    fixes: list[int] = []
    decoder = json.JSONDecoder()
    for num, line in enumerate(data.splitlines(keepends=True), 1):
        item = line.rstrip(b"\r\n")
        if item and line.endswith(b"\n") and (not item.endswith(b"|") or
                                              item.endswith(b"||") and not item.endswith(b"|||")):
            try:
                text = item.decode("utf-8")
                header, pos = decoder.raw_decode(text)
                if not isinstance(header, dict) or not header.get("type") or text[pos:pos + 2] != "||":
                    raise ValueError("invalid record envelope")
                payload = text[pos + 2:]
                if payload:
                    if not isinstance(json.loads(payload), dict):
                        raise ValueError("invalid record payload")
                elif not header.get("id") or "ticket" not in header:
                    raise ValueError("unidentified empty operation")
            except (UnicodeError, ValueError) as exc:
                raise ValueError(f"refusing to guess record at line {num}: {exc}") from exc
            line = item + b"|" + line[len(item):]
            fixes.append(num)
        out.extend(line)
    return bytes(out), fixes


def append_records(data: bytes, records: list[str]) -> bytes:
    """Join whole closed records to the existing stream without gluing the old EOF."""
    if not records:
        return data
    if any(not r or "\n" in r or "\r" in r for r in records):
        raise ValueError("expected one record per line")
    prefix = data if not data or data.endswith(b"\n") else data + b"\n"
    joined = prefix + ("\n".join(records) + "\n").encode("utf-8")
    return fix_record_boundaries(joined)[0]


def normalize(path: Path, *, boundaries_only: bool = False) -> int:
    original = path.read_bytes()
    corrected, fixed = fix_record_boundaries(original)
    if boundaries_only:
        if fixed:
            path.write_bytes(corrected)
        return len(fixed)
    lines = corrected.decode("utf-8").splitlines(keepends=True)
    changed = len(fixed)
    output: list[str] = []
    for line in lines:
        body = line.rstrip("\r\n")
        newline = line[len(body):]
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
    parser = argparse.ArgumentParser(description="Audit staging, or normalize after a unique backup.")
    parser.add_argument("--apply", action="store_true", help="without this switch no files are written")
    parser.add_argument("--boundaries-only", action="store_true", help="preserve all geometry/payload bytes")
    args = parser.parse_args()
    if not STAGING.is_dir() or STAGING.resolve() != STAGING:
        raise SystemExit("staging is absent or redirected")
    paths = sorted(p for p in STAGING.rglob("*") if p.suffix in {".epcb2", ".esch2", ".epan2"})
    if any(p.resolve() != p for p in paths):
        raise SystemExit("unexpected link in staging")
    pending = {p: fix_record_boundaries(p.read_bytes())[1] for p in paths}
    print(json.dumps({"boundary_lines": {str(p.relative_to(STAGING)): v for p, v in pending.items() if v}}))
    if not args.apply:
        return 0
    backup = Path(tempfile.mkdtemp(prefix="034-original-", dir=BACKUPS))
    for path in paths:
        copy = backup / path.relative_to(STAGING)
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, copy)
        if path.read_bytes() != copy.read_bytes():
            raise RuntimeError(f"backup mismatch: {path}")
    print(json.dumps({"backup": str(backup)}, ensure_ascii=False))
    for path in paths:
        if path.read_bytes() != (backup / path.relative_to(STAGING)).read_bytes():
            raise RuntimeError(f"source changed after backup: {path}")
        count = normalize(path, boundaries_only=args.boundaries_only)
        if count:
            print(path.relative_to(STAGING), count)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
