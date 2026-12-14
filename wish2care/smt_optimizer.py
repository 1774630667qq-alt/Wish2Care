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

CHANGEOVER_CENTS = 2000


def _cost(part: str) -> float:
    return float(CATALOG.get(part, {}).get("cost_rmb", 1.0))


def _sku(part: str) -> str | None:
    entry = CATALOG[part]
    library_class = entry.get("jlcpcb_class", entry.get("library_class"))
    if library_class != entry.get("library_class") or library_class not in {"Basic Part", "Extended Part"}:
        raise ValueError(f"missing or conflicting library class for {part}")
    if library_class == "Basic Part":
        return None
    if not entry.get("lcsc_id"):
        raise ValueError(f"unbound extended part: {part}")
    return entry["lcsc_id"]


def _cents(part: str) -> int:
    return round(_cost(part) * 100)


def quote_bom(parts: Iterable[str]) -> dict[str, Any]:
    """Count placements, deduplicate setup fees by supplier ID across role aliases."""
    count, basic, cents = 0, 0, 0
    extended = set()
    for part in parts:
        count += 1
        cents += _cents(part)
        sku = _sku(part)
        if sku is None:
            basic += 1
        else:
            extended.add(sku)
    setup = CHANGEOVER_CENTS * len(extended)
    return {"basic_count": basic, "basic_part_ratio": basic / count if count else 0,
            "extended_parts": sorted(extended), "unique_extended_count": len(extended),
            "bom_cost_rmb": cents / 100, "setup_rmb": setup / 100,
            "total_cents": cents + setup}


def optimize_smt_boards(boards: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Quote hypothetical sourcing options, never change an electrical design.

    Only instances of the exact baseline part are exchangeable. For example
    the Wet sensor appears once and red indicators must not be counted as
    replacements for green ones. Charge each extended LCSC SKU once across
    all boards, including nonexchangeable parts.
    """
    from collections import Counter

    boards = list(boards)
    population = [Counter(item["catalog_id"] for item in b.get("components", []) if item.get("catalog_id"))
                  for b in boards]
    parts = [part for count in population for part in count.elements()]
    unknown = set(parts) - CATALOG.keys()
    if unknown:
        raise ValueError(f"unknown BOM entries: {sorted(unknown)}")
    baseline = quote_bom(parts)
    independent = sum(len({sku for part in b if (sku := _sku(part))}) for b in population)
    active = {(i, role): entries[part] for i, entries in enumerate(population)
              for role, part in ROLE_BASELINE.items() if entries[part]}
    fixed = [part for part in parts if part not in ROLE_BASELINE.values()]
    fixed_extended = {sku for part in fixed if (sku := _sku(part))}
    selected = {str(i): {} for i in range(len(boards))}
    solver_name = "baseline-only"
    if Optimize is not None and active:
        opt = Optimize()
        indicators: dict[str, list] = {}
        choices, terms = {}, [sum(_cents(part) for part in fixed) + CHANGEOVER_CENTS * len(fixed_extended)]
        for (i, role), count in active.items():
            var = Int(f"board_{i}_{role}")
            choices[i, role] = var
            candidates = ROLE_CANDIDATES[role]
            opt.add(var >= 0, var < len(candidates))
            if role == "status_indicator":
                opt.add(var == candidates.index(ROLE_BASELINE[role]))
            for index, candidate in enumerate(candidates):
                terms.append(If(var == index, count * _cents(candidate), 0))
                sku = _sku(candidate)
                if sku and sku not in fixed_extended:
                    indicators.setdefault(sku, []).append(var == index)
        for sku, uses in indicators.items():
            indicator = Bool("extended_" + sku)
            opt.add(indicator == Or(*uses))
            terms.append(If(indicator, CHANGEOVER_CENTS, 0))
        total = Sum(terms)
        opt.minimize(total)
        opt.minimize(Sum(list(choices.values())))
        if opt.check().r != 1:
            raise ValueError("no feasible SMT cost model")
        model = opt.model()
        solver_name = "z3.Optimize"
        for (i, role), var in choices.items():
            selected[str(i)][role] = ROLE_CANDIDATES[role][model.eval(var).as_long()]
    else:
        for i, role in active:
            selected[str(i)][role] = ROLE_BASELINE[role]
    projected = fixed + [selected[str(i)][role] for (i, role), count in active.items() for _ in range(count)]
    selected_quote = quote_bom(projected)
    objective = selected_quote["total_cents"]
    if len(projected) != len(parts) or (solver_name == "z3.Optimize" and model.eval(total).as_long() != objective):
        raise AssertionError("SMT model and reconstructed BOM disagree")
    return {"schema": "wish2care.smt-economics/v3", "board_count": len(boards),
            **baseline, "selected_extended_parts": selected_quote["extended_parts"],
            "estimated_changeover_savings_rmb": (independent - baseline["unique_extended_count"]) * CHANGEOVER_CENTS / 100,
            "independent_extended_count": independent,
            "selected_roles": selected,
            "role_quantities": {f"{i}:{role}": count for (i, role), count in active.items()},
            "cost": len(parts), "solver": solver_name, "objective_cents": objective,
            "objective": objective / 100, "projected_bom_rmb": selected_quote["bom_cost_rmb"],
            "selected_setup_rmb": selected_quote["setup_rmb"], "scope": "cost study only; no substitution applied"}


def optimize(boards: Iterable[dict[str, Any]]) -> dict[str, Any]:
    return optimize_smt_boards(boards)
