"""Read EasyEDA source operations, respecting document boundaries and deletions."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterator

Row = tuple[dict[str, Any], dict[str, Any] | None]
_DECODER = json.JSONDecoder()


def parse_record(raw: str) -> Row:
    """Split two JSON objects; payload may be the empty deletion operation."""
    header, end = _DECODER.raw_decode(raw)
    if not isinstance(header, dict) or "type" not in header or raw[end:end + 2] != "||":
        raise ValueError("invalid record envelope")
    body = raw[end + 2:].removesuffix("|")
    payload = json.loads(body) if body else None
    if payload is not None and not isinstance(payload, dict):
        raise ValueError("record is not an object")
    return header, payload


def stream(path: Path) -> Iterator[Row]:
    with path.open(encoding="utf-8-sig") as source:
        for line, text in enumerate(source, 1):
            raw = text.rstrip("\n")
            if not raw:
                continue
            if text.endswith("\n") and (not raw.endswith("|") or
                                        (raw.endswith("||") and not raw.endswith("|||"))):
                raise ValueError(f"{path.name}:{line}: missing record terminator")
            try:
                yield parse_record(raw)
            except ValueError as exc:
                raise ValueError(f"{path.name}:{line}: {exc}") from exc


def effective_records(path: Path, document: str) -> list[tuple[dict, dict]]:
    """Take only surviving operations from ONE main document, never its libraries."""
    alive: dict[tuple[str, str], tuple[dict, dict]] = {}
    active = False
    count = 0
    for header, body in stream(path):
        kind = header["type"]
        if kind == "DOCHEAD":
            active = bool(body and body.get("docType") == document)
            count += int(active)
        if not active:
            continue
        key = (kind, str(header.get("id", "")))
        if body is None:
            alive.pop(key, None)
        else:
            alive[key] = (header, body)
    if count != 1:
        raise ValueError(f"{path.name}: expected one {document}, found {count}")
    return list(alive.values())


def spacing_mil(records: list[tuple[dict, dict]]) -> list[float]:
    """EasyEDA 4.1 stores ruleContext.safeSpacing[].content in internal mil.

    The UI display field 'unit' may be mm even when the matrix was serialized
    in mil (e.g. 0.09 mm appears as 3.5433). Do not count layer IDs or flags.
    """
    values = []
    for header, body in records:
        if header["type"] != "RULE":
            continue
        ctx = body.get("ruleContext", {})
        if not isinstance(ctx, dict) or "safeSpacing" not in ctx:
            continue
        rows = ctx["safeSpacing"]
        if not isinstance(rows, list) or not rows:
            raise ValueError("missing spacing matrix")
        for layer in rows:
            if not isinstance(layer, dict) or not isinstance(layer.get("content"), list) or not layer["content"]:
                raise ValueError("invalid spacing layer")
            for row in layer["content"]:
                if not isinstance(row, list) or not row:
                    raise ValueError("invalid spacing row")
                for cell in row:
                    if isinstance(cell, bool) or not isinstance(cell, (int, float)) or not 0 <= cell < 1000:
                        raise ValueError("invalid spacing cell")
                    values.append(float(cell))
    return values
