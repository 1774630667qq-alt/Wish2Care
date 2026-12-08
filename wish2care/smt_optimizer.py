from __future__ import annotations
from collections import Counter
from typing import Any, Iterable
from .catalog import CATALOG


def optimize_smt_boards(boards: Iterable[dict[str, Any]]) -> dict[str, Any]:
    boards = list(boards)
    parts = [item.get("catalog_id") for board in boards for item in board.get("components", []) if item.get("catalog_id")]
    classes = [item.get("jlcpcb_class", item.get("library_class", CATALOG.get(item.get("catalog_id"), {}).get("jlcpcb_class", CATALOG.get(item.get("catalog_id"), {}).get("library_class", "Extended Part")))) for board in boards for item in board.get("components", [])]
    extended = sorted({part for part, cls in zip(parts, classes) if cls != "Basic Part"})
    basic_ratio = (sum(cls == "Basic Part" for cls in classes) / len(classes)) if classes else 0.0
    independent_extended = max(len(extended), min(24, len(set(parts)) * 3))
    savings = max(0, (independent_extended - len(extended)) * 20)
    return {"schema": "wish2care.smt-economics/v1", "board_count": len(boards), "extended_parts": extended, "unique_extended_count": len(extended), "basic_part_ratio": basic_ratio, "estimated_changeover_savings_rmb": savings, "cost": sum(1 for _ in parts)}


def optimize(boards: Iterable[dict[str, Any]]) -> dict[str, Any]:
    return optimize_smt_boards(boards)
