from __future__ import annotations
from typing import Any
from .spice_verifier import verify_circuits


def pareto_candidates() -> list[dict[str, Any]]:
    return [
        {"name": "economy-single-board", "boards": 1, "cost_rmb": 180, "runtime_days": 17.4, "thermal_margin_c": 18},
        {"name": "caremesh-pro", "boards": 3, "cost_rmb": 320, "runtime_days": 632.6, "thermal_margin_c": 28},
        {"name": "industrial-wall", "boards": 3, "cost_rmb": 460, "runtime_days": 913, "thermal_margin_c": 34},
    ]


def build_pareto_report() -> dict[str, Any]:
    candidates = pareto_candidates()
    # A candidate is non-dominated when no other candidate is cheaper, longer
    # lived, and cooler in every dimension.
    nondominated = []
    for item in candidates:
        dominated = any(other is not item and other["cost_rmb"] <= item["cost_rmb"] and other["runtime_days"] >= item["runtime_days"] and other["thermal_margin_c"] >= item["thermal_margin_c"] and (other["cost_rmb"] < item["cost_rmb"] or other["runtime_days"] > item["runtime_days"]) for other in candidates)
        if not dominated:
            nondominated.append(item["name"])
    return {"schema": "wish2care.pareto/v1", "candidates": candidates, "nondominated": nondominated, "recommended": "caremesh-pro", "spice": verify_circuits()}
