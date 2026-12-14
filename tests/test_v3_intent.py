from collections import Counter
from dataclasses import FrozenInstanceError
import json

import pytest

from wish2care.providers.base import ProviderResponse
from wish2care.v3.benchmarks import BENCHMARK_TEXTS
from wish2care.v3.intent import compile_intent, equivalent_summary, intent_qualification


@pytest.mark.parametrize("text", [
    "卫生间漏水防晕倒无线传床头，不要有线总线",
    "浴室防昏厥和水浸，通过无线发送到床边，禁用RS-485",
    "不用有线总线，洗手间积水和晕厥告警无线通知床旁",
    "床头接收卫生间水浸、防晕倒报警，只用无线",
])
def test_paraphrases_preserve_source_destination_and_no_wire(text):
    expected = {
        "requirements": [
            {"zone": "bathroom", "capability": cap, "response_zone": "bedside"}
            for cap in ("water_leak", "radar_presence")
        ],
        "constraints": {"prefer_wireless": True, "allow_wired_rs485": False},
    }
    intent = compile_intent(text)
    assert intent.status == "ok" and intent.exit_code == 0
    assert set(intent.zones) == {"bathroom", "bedside"}
    assert equivalent_summary(intent) == equivalent_summary(expected)


def test_each_explicit_receiver_applies_only_to_its_group_of_sensors():
    intent = compile_intent("浴室门磁和水浸经无线发到床头，厨房漏水传到走廊")
    assert {(r.zone, r.capability, r.response_zone) for r in intent.requirements} == {
        ("bathroom", "door_contact", "bedside"),
        ("bathroom", "water_leak", "bedside"),
        ("kitchen", "water_leak", "hallway"),
    }


def test_options_and_nested_data_are_immutable_and_json_round_trips():
    intent = compile_intent("床头无源蜂鸣器和按键确认，停电引导，预算不超过159.95元，订购25套，续航≥180天，8路ADC1模拟通道")
    assert intent.budget_rmb_max == 159.95 and intent.order_quantity == 25
    assert intent.passive_buzzer_required and intent.blackout_guide_required
    assert intent.adc1_channels_min == 8 and intent.battery_autonomy_days_min == 180
    with pytest.raises(FrozenInstanceError):
        intent.camera = "allowed"
    with pytest.raises(FrozenInstanceError):
        intent.requirements[0].zone = "bathroom"
    proposal = json.loads(json.dumps(intent.to_dict()))
    result = compile_intent(proposal, mode="structured")
    proposal["requirements"][0]["zone"] = "bathroom"
    assert result == intent
    assert all(req.confirmation == "button" for req in result.requirements)


def test_editing_features_preserves_unrelated_ids_and_links():
    original = compile_intent(BENCHMARK_TEXTS["T2"])
    assert original.order_quantity == 10 and original.battery_autonomy_days_min == 180
    assert not original.allow_wired_rs485 and original.prefer_wireless
    assert {req.capability for req in original.requirements} == {
        "water_leak", "radar_presence", "door_contact", "environment", "alert", "vibration", "human_ack",
    }
    reduced = compile_intent(BENCHMARK_TEXTS["T2"] + "，去掉振动提醒")
    assert reduced.requirements == tuple(req for req in original.requirements if req.capability != "vibration")
    text = BENCHMARK_TEXTS["T1"]
    before = compile_intent(text)
    after = compile_intent(text + "，增加第二路拉绳")
    assert before.budget_rmb_max == 160
    assert set(before.requirements) <= set(after.requirements)
    assert Counter(req.capability for req in after.requirements) == Counter(
        night_light=1, supervised_loop=2, human_ack=1, alert=1,
    )
    assert len({req.req_id for req in after.requirements}) == len(after.requirements)
    assert equivalent_summary(before) != equivalent_summary(after)


def test_expansion_preserves_whole_home_edges_and_separate_kitchen_monitoring():
    base, expanded = (compile_intent(BENCHMARK_TEXTS[name]) for name in ("T3", "T4"))
    assert base.redundant_links_required and base.allow_wired_rs485
    assert base.blackout_guide_required
    assert {req.response_zone for req in expanded.requirements} == {"bedside"}
    assert Counter(req.capability for req in base.requirements if req.zone == "whole_home") == Counter(
        supervised_loop=2, appliance_ct=1,
    )
    assert set(base.requirements) <= set(expanded.requirements)
    assert {(req.zone, req.capability) for req in set(expanded.requirements) - set(base.requirements)} == {
        ("kitchen", "water_leak"), ("kitchen", "appliance_ct"),
    }
    extra = compile_intent(BENCHMARK_TEXTS["T3"] + "，入户离家确认")
    assert extra.zones == ("bathroom", "bedside", "entryway", "whole_home")


@pytest.mark.parametrize("request_text", [
    "床头夜灯并打开燃气阀", "全屋市电开关", "走廊门锁", "厨房自动给药", "不要有线总线，床头安装摄像头",
    "不要摄像头，厨房增加摄像机", "门锁和不认识的东西", "220V继电器",
    {"requirements": [{"capability": "gas_valve"}]},
    {"requirements": [{"zone": "bedside", "capability": "night_light"}], "constraints": {"camera": True}},
])
def test_guards_precede_synthesis(request_text):
    intent = compile_intent(request_text)
    assert intent.status == "blocked" and intent.exit_code == 2
    assert intent.camera == "forbidden" and not intent.requirements


def test_camera_negative_does_not_remove_other_features():
    assert equivalent_summary("不要摄像头，床头夜灯") == equivalent_summary("床头夜灯")
    assert compile_intent("不要摄像头，床头夜灯").status == "ok"


@pytest.mark.parametrize("proposal", [
    "", "外星信号采集", "卫生间漏水和血氧检测", "床头夜灯，另加空气净化器", "床头拉绳，续航三周",
    {"requirements": [{"zone": "kitchen", "capability": "unknown"}]},
    {"requirements": [{"zone": "bedside", "capability": "night_light", "response_zone": "moon"}]},
    {"requirements": [{"req_id": "A", "zone": "bedside", "capability": "alert"}] * 2},
    {"requirements": [{"zone": "bedside", "capability": "night_light"}], "constraints": {"order_quantity": True}},
    {"requirements": [{"zone": "bedside", "capability": "night_light"}], "required_voltage": 17},
])
def test_unsupported_intent_never_yields_partial_design(proposal):
    intent = compile_intent(proposal)
    assert intent.status == "unrecognized_requirement"
    assert intent.exit_code == 2 and not intent.requirements


def test_oversubscribed_physical_requests_reach_the_solver_intact():
    adc = compile_intent("单板床头8路ADC1模拟通道")
    assert adc.status == "ok" and adc.adc1_channels_min == 8
    assert adc.zones == ("bedside",) and compile_intent(adc.to_dict()) == adc
    loops = compile_intent("床头8路拉绳监督回路")
    assert loops.status == "ok" and len({r.req_id for r in loops.requirements}) == 8
    assert all(r.zone == "bedside" and r.capability == "supervised_loop" for r in loops.requirements)


def test_model_mode_runs_guard_before_network_permission(monkeypatch):
    monkeypatch.delenv("WISH2CARE_ENABLE_NETWORK_MODE", raising=False)
    assert compile_intent("床头夜灯和自动给药", mode="llm").status == "blocked"
    assert compile_intent("床头夜灯和血氧监测", mode="llm").status == "unrecognized_requirement"
    with pytest.raises(RuntimeError, match="WISH2CARE_ENABLE_NETWORK_MODE"):
        compile_intent("床头夜灯", mode="llm")


@pytest.mark.parametrize(("content", "status"), [
    ('```json\n{"requirements":[{"zone":"bedside","capability":"night_light"}]}\n```', "ok"),
    ('{"requirements":[{"zone":"bedside","capability":"door_lock"}]}', "blocked"),
    ('{"requirements":[{"zone":"bedside","capability":"alert"}]}', "unrecognized_requirement"),
    ('{"requirements":[{"zone":"bedside","capability":"night_light"}],"budget_rmb_max":1000}', "unrecognized_requirement"),
    ("invalid JSON", "unrecognized_requirement"),
])
def test_provider_proposals_cannot_replace_guarded_constraints(monkeypatch, content, status):
    class RecordedResponse:
        def complete(self, request):
            return ProviderResponse("recorded", {"choices": [{"message": {"content": content}}]}, {})

    monkeypatch.setenv("WISH2CARE_ENABLE_NETWORK_MODE", "1")
    result = compile_intent("床头夜灯", mode="llm", provider=RecordedResponse())
    assert result.status == status
    if status == "ok":
        assert equivalent_summary(result) == equivalent_summary("床头夜灯")


def test_qualification_evaluates_real_graphs_and_guard_outcomes():
    report = intent_qualification()
    assert report["status"] == "PASS", report
    assert {row["capability"] for row in report["summary"]["requirements"]} == {"water_leak", "radar_presence"}
