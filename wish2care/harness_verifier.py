from __future__ import annotations
from typing import Any, Iterable


EXPECTED_RS485 = ["A", "B", "GND"]


def verify_harness(source: Iterable[str], target: Iterable[str], expected: list[str] | None = None) -> dict[str, Any]:
    expected = expected or EXPECTED_RS485
    source = list(source); target = list(target)
    errors = []
    if source != expected:
        errors.append({"code": "SOURCE_ORDER", "expected": expected, "actual": source})
    if target != expected:
        errors.append({"code": "MIRROR_SHORT", "expected": expected, "actual": target})
    return {"ok": not errors, "errors": errors, "source": source, "target": target, "expected": expected}


def verify_links(links: Iterable[dict[str, Any]]) -> dict[str, Any]:
    reports = [verify_harness(item.get("source_pins", []), item.get("target_pins", []), item.get("expected")) for item in links]
    return {"ok": all(item["ok"] for item in reports), "links": reports}
