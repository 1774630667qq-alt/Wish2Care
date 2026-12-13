from __future__ import annotations

from typing import Any, Iterable
from .catalog import CATALOG

try:
    from z3 import Bool, Int, Optimize, Or, Sum, If
except ImportError:  # pragma: no cover
    Bool = Int = Optimize = Or = Sum = If = None


ROLE_CANDIDATES = {
    "regulator": ("ldo_me6211_3v3", "ldo_tlv75733_1a", "ldo_xc6206_3v3"),
    "low_side_switch": ("nmos_ao3400a", "nmos_2n7002"),
    "environment_sensor": ("temp_hum_sht30", "temp_hum_hdc1080", "env_bme280"),
    "status_indicator": ("led_green_0603", "led_red_0603"),
}

ROLE_BASELINE = {
    "regulator": "ldo_me6211_3v3",
    "low_side_switch": "nmos_ao3400a",
    "environment_sensor": "temp_hum_sht30",
    "status_indicator": "led_green_0603",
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
    bom_cost = sum(_cost(part) for part in parts)
    selected: dict[str, dict[str, str]] = {}
    objective = bom_cost
    solver_name = "deterministic-fallback"
    selected_extended: set[str] = set()
    if Optimize is not None:
        opt = Optimize()
        choices: dict[tuple[int, str], Any] = {}
        # ``bom_cost`` already contains the baseline family.  Candidate terms
        # are deltas from the part they replace, so a selected alternative is
        # never charged in addition to the original component.
        terms = [int(round(bom_cost * 100))]
        for board_index in range(len(boards)):
            for role, candidates in ROLE_CANDIDATES.items():
                choice = Int(f"board_{board_index}_{role}")
                opt.add(choice >= 0, choice < len(candidates))
                choices[(board_index, role)] = choice
                baseline = _cost(ROLE_BASELINE[role])
                terms.append(Sum([If(choice == candidate_index, int(round((_cost(candidate) - baseline) * 100)), 0)
                                  for candidate_index, candidate in enumerate(candidates)]))
        # Each distinct Extended Part candidate costs one actual 2000-cent
        # changeover.  The indicator is linked to every role selection that
        # uses that exact catalog ID, so the objective is a real BOM cost.
        candidate_ids = sorted({part for candidates in ROLE_CANDIDATES.values() for part in candidates
                                if CATALOG.get(part, {}).get("jlcpcb_class", CATALOG.get(part, {}).get("library_class")) != "Basic Part"})
        indicators = {}
        for part in candidate_ids:
            indicator = Bool(f"extended_{part}")
            uses = [choice == index for (board_index, role), choice in choices.items()
                    for index, candidate in enumerate(ROLE_CANDIDATES[role]) if candidate == part]
            opt.add(indicator == Or(*uses))
            indicators[part] = indicator
            terms.append(If(indicator, 2000, 0))
        total_cost_cents = Sum(terms)
        handle = opt.minimize(total_cost_cents)
        if opt.check().r == 1:
            model = opt.model()
            solver_name = "z3.Optimize"
            selected = {str(index): {role: ROLE_CANDIDATES[role][model.eval(choice).as_long()]
                       for role in ROLE_CANDIDATES for (board_index, role_name), choice in choices.items()
                       if board_index == index and role_name == role} for index in range(len(boards))}
            selected_extended = {part for part, indicator in indicators.items() if bool(model.eval(indicator))}
            objective = model.eval(total_cost_cents).as_long() / 100.0
    if not selected:
        role_delta = 0.0
        for index, _board in enumerate(boards):
            selected[str(index)] = {}
            for role, candidates in ROLE_CANDIDATES.items():
                choice = min(candidates, key=lambda part: (_cost(part), part))
                selected[str(index)][role] = choice
                role_delta += _cost(choice) - _cost(ROLE_BASELINE[role])
                if CATALOG.get(choice, {}).get("jlcpcb_class", CATALOG.get(choice, {}).get("library_class")) != "Basic Part":
                    selected_extended.add(choice)
        objective = bom_cost + role_delta + 20.0 * len(selected_extended)
    unique_extended = sorted(set(extended) | selected_extended)
    return {"schema": "wish2care.smt-economics/v2", "board_count": len(boards),
            "extended_parts": unique_extended, "selected_extended_parts": sorted(selected_extended), "unique_extended_count": len(unique_extended),
            "basic_part_ratio": basic_ratio, "estimated_changeover_savings_rmb": max(0, (independent_extended - len(unique_extended)) * 20),
            "independent_extended_count": independent_extended, "bom_cost_rmb": bom_cost,
            "selected_roles": selected, "cost": len(parts), "solver": solver_name, "objective_cents": int(round(objective * 100)),
            "objective": round(objective, 4)}


def optimize(boards: Iterable[dict[str, Any]]) -> dict[str, Any]:
    return optimize_smt_boards(boards)
