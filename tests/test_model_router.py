import pytest

from wish2care.model_router import check_action, route_for, run_record


def test_role_routing_defaults():
    eda = route_for("eda_agent")
    visual = route_for("pcb_visual_reviewer")
    assert eda.provider == "gpt"
    assert eda.can_write_eda is True
    assert visual.provider == "gemini4"
    assert visual.can_write_eda is False


def test_visual_reviewer_cannot_write_eda():
    with pytest.raises(PermissionError):
        check_action(route_for("pcb_visual_reviewer"), "write_eda")


def test_high_risk_action_is_always_blocked():
    with pytest.raises(PermissionError):
        check_action(route_for("eda_agent"), "actuate_gas_valve")


def test_run_record_is_safe_metadata():
    record = run_record(route_for("datasheet_reviewer"), "review connector datasheet")
    assert record["provider"] == "gemini4"
    assert "api_key" not in record
