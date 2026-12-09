"""Dynamic cost, endurance, and thermal Pareto analysis."""
from __future__ import annotations

from typing import Any

from .catalog import CATALOG
from .families.care_mesh_pro import build_care_mesh_pro
from .spice_verifier import verify_circuits


def _bom_cost(family, ldo: str) -> tuple[float, float, list[str]]:
    total = 0.0
    basic = 0
    extended: set[str] = set()
    count = 0
    for board in family.boards:
        for item in board.components:
            key = ldo if item.catalog_id in {"ldo_me6211_3v3", "ldo_tlv75733_1a", "ldo_xc6206_3v3"} else item.catalog_id
            record = CATALOG.get(key, {})
            total += float(record.get("cost_rmb", 0.0))
            count += 1
            if record.get("jlcpcb_class", record.get("library_class")) == "Basic Part":
                basic += 1
            else:
                extended.add(str(record.get("lcsc_id", key)))
    return total, (basic / count if count else 0.0), sorted(extended)


def _candidate(name: str, ldo: str, sensor: str, * , family=None) -> dict[str, Any]:
    family = family or build_care_mesh_pro()
    cost, basic_ratio, extended = _bom_cost(family, ldo)
    ldo_record = CATALOG[ldo]
    iq_ma = float(ldo_record.get("iq_ua", 0.0)) / 1000.0
    sensor_iq = float(CATALOG.get(sensor, {}).get("iq_ua", 0.0)) / 1000.0
    average_ma = max(0.5, iq_ma + sensor_iq + 0.12 * 80.0)
    runtime_days = (2200.0 / average_ma) * 24.0 / 24.0
    dropout = float(ldo_record.get("v_dropout_mv", 0.0))
    thermal_loss_w = max(0.0, (3.7 - 3.3) * average_ma / 1000.0)
    r_theta = float(ldo_record.get("r_theta_ja") or 110.0)
    junction_c = 25.0 + thermal_loss_w * r_theta
    thermal_margin = 125.0 - junction_c
    feasible = dropout < 400.0
    reason = "feasible low-dropout path" if feasible else "single-cell headroom lost to LDO dropout"
    return {"name": name, "ldo": ldo, "sensor": sensor, "boards": len(family.boards), "cost_rmb": round(cost, 3), "basic_part_ratio": basic_ratio, "unique_extended_parts": extended, "runtime_days": runtime_days, "average_current_ma": average_ma, "thermal_margin_c": thermal_margin, "dropout_mv": dropout, "feasible": feasible, "rejection_reason": None if feasible else reason}


def pareto_candidates() -> list[dict[str, Any]]:
    family = build_care_mesh_pro()
    return [_candidate("caremesh-me6211-sht30", "ldo_me6211_3v3", "temp_hum_sht30", family=family), _candidate("caremesh-tlv75733-hdc1080", "ldo_tlv75733_1a", "temp_hum_hdc1080", family=family), _candidate("caremesh-ams1117-bme280", "reg_3v3", "env_bme280", family=family)]


def _dominated(item: dict[str, Any], candidates: list[dict[str, Any]]) -> bool:
    if not item["feasible"]:
        return True
    return any(other is not item and other["feasible"] and other["cost_rmb"] <= item["cost_rmb"] and other["runtime_days"] >= item["runtime_days"] and other["thermal_margin_c"] >= item["thermal_margin_c"] and (other["cost_rmb"] < item["cost_rmb"] or other["runtime_days"] > item["runtime_days"] or other["thermal_margin_c"] > item["thermal_margin_c"]) for other in candidates)


def build_pareto_report() -> dict[str, Any]:
    candidates = pareto_candidates()
    nondominated = [item["name"] for item in candidates if not _dominated(item, candidates)]
    return {"schema": "wish2care.pareto/v2", "candidates": candidates, "nondominated": nondominated, "recommended": nondominated[0] if nondominated else None, "spice": verify_circuits()}
