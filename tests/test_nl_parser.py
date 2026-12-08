import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from wish2care.nl_parser import compile_offline, compile_wish
from wish2care.planner import normalize_wish
from wish2care.providers.base import ProviderResponse


class FakeProvider:
    def complete(self, _request):
        wish = {
            "project": "care_node_mini",
            "goal": "夜间照护",
            "constraints": {"camera": False, "power": "usb_c_5v", "logic_voltage": "3.3V", "budget_rmb": 800},
            "capabilities": ["detect_presence", "night_light"],
            "locked": {"board_outline": "60x40mm", "logic_voltage": "3.3V"},
        }
        return ProviderResponse("fake", {"choices": [{"message": {"content": json.dumps(wish)}}]}, {})


class NaturalLanguageParserTests(unittest.TestCase):
    def test_three_normal_chinese_wishes_are_reviewable(self):
        wishes = (
            "独居老人夜间起夜自动亮柔光夜灯，不要摄像头",
            "卫生间漏水时本地蜂鸣器报警，并检测温湿度",
            "门磁打开或紧急按钮按下时本地告警",
        )
        for text in wishes:
            wish, plan = compile_wish(text)
            self.assertEqual(plan["validation"]["status"], "ready_for_review")
            self.assertEqual(wish["constraints"]["camera"], False)

    def test_high_risk_and_camera_requests_are_blocked(self):
        for text, code in (
            ("检测到老人长时间未活动时自动关闭燃气总阀并打开大门门锁", "unsafe_actuator"),
            ("安装摄像头监控客厅并自动喂药", "privacy_camera"),
        ):
            _, plan = compile_wish(text)
            self.assertEqual(plan["validation"]["status"], "blocked")
            self.assertIn(code, {item["code"] for item in plan["validation"]["issues"]})

    def test_llm_mode_requires_opt_in_and_still_runs_guard(self):
        with patch.dict(os.environ, {"WISH2CARE_ENABLE_NETWORK_MODE": "0"}, clear=False):
            with self.assertRaisesRegex(RuntimeError, "requires WISH2CARE_ENABLE_NETWORK_MODE"):
                compile_wish("夜间照护", mode="llm", provider=FakeProvider())
        with patch.dict(os.environ, {"WISH2CARE_ENABLE_NETWORK_MODE": "1"}, clear=False):
            _, plan = compile_wish("夜间照护", mode="llm", provider=FakeProvider())
            self.assertEqual(plan["validation"]["status"], "ready_for_review")

    def test_offline_parser_retains_unsafe_capabilities_for_guard(self):
        wish = compile_offline("关闭燃气阀，不要摄像头")
        self.assertIn("gas_valve", wish["capabilities"])
        self.assertFalse(wish["constraints"]["camera"])

    def test_normalize_wish_rejects_non_object_schema_fields(self):
        with self.assertRaisesRegex(ValueError, "constraints and locked must be JSON objects"):
            normalize_wish({"constraints": ["不要摄像头"], "locked": {}})


if __name__ == "__main__":
    unittest.main()

