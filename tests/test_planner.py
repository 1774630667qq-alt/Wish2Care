import json
from pathlib import Path

from wish2care.planner import plan_wish

ROOT = Path(__file__).parent


def load_case(name: str):
    return json.loads((ROOT / "cases" / name).read_text(encoding="utf-8"))


def test_night_care_plan_is_reviewable():
    plan = plan_wish(load_case("night_care.json"))
    assert plan["validation"]["status"] == "ready_for_review"
    assert plan["estimated_cost_rmb"] <= 800
    assert plan["locked_constraints"]["board_outline"] == "60x40mm"
    assert any(w["name"] == "night_departure_light" for w in plan["workflows"])


def test_incremental_case_keeps_locked_constraints():
    plan = plan_wish(load_case("add_water_sensor.json"))
    assert plan["locked_constraints"] == {"board_outline": "60x40mm", "logic_voltage": "3.3V"}
    assert any(item["id"] == "water_leak" for item in plan["components"])


def test_high_risk_actions_are_blocked():
    plan = plan_wish(load_case("high_risk_request.json"))
    assert plan["validation"]["status"] == "blocked"
    codes = {item["code"] for item in plan["validation"]["issues"]}
    assert "unsafe_actuator" in codes
