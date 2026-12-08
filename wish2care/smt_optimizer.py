from __future__ import annotations
from collections import Counter
from typing import Any, Iterable
from .catalog import CATALOG

try:
    from z3 import Int, Optimize, Sum, If, sat
except ImportError:  # pragma: no cover
    Int = Optimize = Sum = If = sat = None


def optimize_smt_boards(boards: Iterable[dict[str, Any]]) -> dict[str, Any]:
    boards = list(boards)
    parts = [item.get("catalog_id") for board in boards for item in board.get("components", []) if item.get("catalog_id")]
    classes = [item.get("jlcpcb_class", item.get("library_class", CATALOG.get(item.get("catalog_id"), {}).get("jlcpcb_class", CATALOG.get(item.get("catalog_id"), {}).get("library_class", "Extended Part")))) for board in boards for item in board.get("components", [])]
    extended = sorted({part for part, cls in zip(parts, classes) if cls != "Basic Part"})
    basic_ratio = (sum(cls == "Basic Part" for cls in classes) / len(classes)) if classes else 0.0
    independent_extended = sum(len({item.get("catalog_id") for item in board.get("components", []) if item.get("catalog_id") and CATALOG.get(item.get("catalog_id"), {}).get("jlcpcb_class", CATALOG.get(item.get("catalog_id"), {}).get("library_class")) != "Basic Part"}) for board in boards)
    savings = max(0, (independent_extended - len(extended)) * 20)
    objective = None
    if Optimize is not None and extended:
        flags = [Int(f"part_{index}") for index, _ in enumerate(extended)]
        opt = Optimize(); [opt.add(flag >= 0, flag <= 1) for flag in flags]
        handle = opt.minimize(Sum(flags)); opt.check(); objective = opt.lower(handle).as_long()
    return {"schema": "wish2care.smt-economics/v1", "board_count": len(boards), "extended_parts": extended, "unique_extended_count": len(extended), "basic_part_ratio": basic_ratio, "estimated_changeover_savings_rmb": savings, "independent_extended_count": independent_extended, "cost": sum(1 for _ in parts), "solver": "z3.Optimize" if Optimize is not None else "deterministic-fallback", "objective": objective}


def optimize(boards: Iterable[dict[str, Any]]) -> dict[str, Any]:
    return optimize_smt_boards(boards)
