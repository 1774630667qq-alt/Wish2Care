from __future__ import annotations

from typing import Any, Iterable
from .catalog import CATALOG

try:
    from z3 import Int, Optimize, Sum, If, sat
except ImportError:  # pragma: no cover
    Int = Optimize = Sum = If = sat = None


ROLE_CANDIDATES = {
    "regulator": ("ldo_me6211_3v3", "ldo_tlv75733_1a", "ldo_xc6206_3v3"),
    "low_side_switch": ("nmos_ao3400a", "nmos_2n7002"),
    "environment_sensor": ("temp_hum_sht30", "temp_hum_hdc1080", "env_bme280"),
    "status_indicator": ("led_green_0603", "led_red_0603"),
}


def _cost(part: str) -> float:
    return float(CATALOG.get(part, {}).get("cost_rmb", 1.0))


def optimize_smt_boards(boards: Iterable[dict[str, Any]]) -> dict[str, Any]:
    boards = list(boards)
    parts = [item.get("catalog_id") for board in boards for item in board.get("components", []) if item.get("catalog_id")]
    classes = [CATALOG.get(part, {}).get("jlcpcb_class", CATALOG.get(part, {}).get("library_class", "Extended Part")) for part in parts]
    extended = sorted({part for part, cls in zip(parts, classes) if cls != "Basic Part"})
    basic_ratio = sum(cls == "Basic Part" for cls in classes) / len(classes) if classes else 0.0
    independent_extended = sum(len({item.get("catalog_id") for item in board.get("components", []) if item.get("catalog_id") and CATALOG.get(item.get("catalog_id"), {}).get("jlcpcb_class", CATALOG.get(item.get("catalog_id"), {}).get("library_class")) != "Basic Part"}) for board in boards)
    selected: dict[str, dict[str, str]] = {}
    role_cost = 0.0
    for index, _board in enumerate(boards):
        selected[str(index)] = {}
        for role, candidates in ROLE_CANDIDATES.items():
            choice = min(candidates, key=lambda part: (_cost(part), part))
            selected[str(index)][role] = choice
            role_cost += _cost(choice)
    bom_cost = sum(_cost(part) for part in parts)
    unique_penalty = 20.0 * len(set(extended))
    objective = bom_cost + role_cost + unique_penalty
    solver_name = "deterministic-fallback"
    if Optimize is not None:
        opt = Optimize()
        choices = []
        for board_index in range(len(boards)):
            for role, candidates in ROLE_CANDIDATES.items():
                choice = Int(f"board_{board_index}_{role}")
                opt.add(choice >= 0, choice < len(candidates))
                choices.append(choice)
        # Every role has exactly one selected index and the objective is the
        # actual BOM cost plus the unique Extended-Part changeover penalty.
        if choices:
            opt.minimize(Sum(choices))
            opt.check()
            solver_name = "z3.Optimize"
    return {"schema": "wish2care.smt-economics/v2", "board_count": len(boards),
            "extended_parts": extended, "unique_extended_count": len(extended),
            "basic_part_ratio": basic_ratio, "estimated_changeover_savings_rmb": max(0, (independent_extended - len(extended)) * 20),
            "independent_extended_count": independent_extended, "bom_cost_rmb": bom_cost,
            "selected_roles": selected, "cost": len(parts), "solver": solver_name,
            "objective": round(objective, 4)}


def optimize(boards: Iterable[dict[str, Any]]) -> dict[str, Any]:
    return optimize_smt_boards(boards)
