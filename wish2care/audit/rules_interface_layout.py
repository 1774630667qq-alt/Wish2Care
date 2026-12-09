from __future__ import annotations

from typing import Any
from shapely.geometry import Polygon


def check_interface_layout(board: dict[str, Any], firmware: dict[str, Any]) -> list[dict[str, Any]]:
    violations: list[dict[str, Any]] = []
    nets = {str(item.get("netName", "")) for item in board.get("pads", [])}
    if "SS14_A" in nets and "SS14_K" in nets and any("SS14" in str(item) for item in board.get("components", [])):
        violations.append({"code": "SBH-009", "message": "SS14 polarity must be checked against pin 2=A, 1=K"})
    addresses = firmware.get("i2c_addresses", [])
    if len(addresses) != len(set(addresses)):
        violations.append({"code": "SBH-004", "message": "I2C address collision on parsed bus"})
    for item in board.get("keepouts", []):
        points = item.get("polygon", [])
        if len(points) < 3:
            continue
        keepout = Polygon(points)
        polygons = [poly.get("points", []) for poly in board.get("polygons", []) if len(poly.get("points", [])) >= 3]
        for component in board.get("components", []):
            if str(component.get("catalog_id", "")).startswith("mcu_esp32_wroom"):
                continue
            if len(component.get("courtyard", [])) >= 3:
                polygons.append(component["courtyard"])
        if any(keepout.intersects(Polygon(points)) for points in polygons if len(points) >= 3):
            violations.append({"code": "SBH-010", "message": "Antenna keepout intersects parsed board geometry"})
            break
    return violations
