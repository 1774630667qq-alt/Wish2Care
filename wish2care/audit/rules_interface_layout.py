from __future__ import annotations
from typing import Any


def check_interface_layout(board: dict[str, Any], firmware: dict[str, Any]) -> list[dict[str, Any]]:
    violations = []
    net_names = {item.get("netName") for item in board.get("pads", [])}
    if "SS14_A" in net_names and "SS14_K" in net_names:
        violations.append({"code": "SBH-008", "message": "SS14 polarity must be checked against pin 2=A, 1=K"})
    addresses = firmware.get("i2c_addresses", [])
    pullup = firmware.get("i2c_pullup_ohm", 10000)
    if len(addresses) != len(set(addresses)) or pullup is None or pullup < 1100:
        violations.append({"code": "SBH-009", "message": "I2C address collision"})
    if firmware.get("antenna_keepout_intrusion") or firmware.get("harness_short"):
        violations.append({"code": "SBH-010", "message": "Antenna keepout or cross-board harness clearance violated"})
    return violations
