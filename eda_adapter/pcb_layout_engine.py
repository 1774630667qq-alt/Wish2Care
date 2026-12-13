"""Geometry source of truth for the three CareMesh Pro boards."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

BOARD_GEOMETRY: dict[str, dict[str, Any]] = {
    "PCB1": {"name": "CareCore-Hub", "width_mm": 85.0, "height_mm": 60.0, "rf_keepout": [58.0, 52.0, 76.0, 59.5], "anchors": {"J1": [5.5, 14.0, 90], "J2": [5.0, 28.0, 90], "J4": [5.0, 43.0, 90], "J5": [24.0, 5.0, 0], "J6": [43.0, 5.0, 0], "J7": [62.0, 5.0, 0], "J8": [20.0, 55.5, 180], "J3": [40.0, 55.5, 180], "U3": [67.0, 46.0, 0], "SW1": [43.0, 30.0, 0], "LED1": [36.0, 41.0, 0], "LED2": [50.0, 41.0, 0], "BZ1": [68.0, 20.0, 0], "U1": [17.5, 21.0, 0], "U2": [22.0, 32.0, 0], "U5": [27.0, 16.0, 0], "U4": [18.5, 43.0, 0]}},
    "PCB2": {"name": "CareSentinel-Wet", "width_mm": 55.0, "height_mm": 42.0, "rf_keepout": [28.0, 34.0, 46.0, 41.5], "anchors": {"J1": [5.0, 13.0, 90], "J3": [5.0, 26.0, 90], "J4": [15.0, 4.5, 0], "J5": [33.0, 4.5, 0], "J2": [50.0, 18.0, 270], "U2": [37.0, 28.0, 0], "U1": [16.0, 15.0, 0], "U3": [16.0, 27.0, 0], "SW1": [17.0, 35.5, 0], "LED1": [24.0, 35.5, 0], "Q1": [24.0, 13.5, 0]}},
    "PCB3": {"name": "CarePager-Mate", "width_mm": 60.0, "height_mm": 55.0, "rf_keepout": [33.0, 47.0, 51.0, 54.5], "anchors": {"J1": [5.5, 14.0, 90], "J2": [5.0, 28.0, 90], "J4": [5.0, 41.0, 90], "J3": [21.0, 50.5, 180], "J5": [43.0, 5.0, 0], "U2": [42.0, 41.0, 0], "SW1": [24.0, 22.0, 0], "BZ1": [43.0, 18.5, 0], "U1": [17.0, 28.0, 0], "U3": [18.0, 40.0, 0], "LED1": [18.0, 12.0, 0], "LED2": [22.0, 12.0, 0], "LED3": [26.0, 12.0, 0], "LED4": [30.0, 12.0, 0]}}
}


def board_layout(board_id: str) -> dict[str, Any]:
    if board_id not in BOARD_GEOMETRY:
        raise KeyError(board_id)
    spec = BOARD_GEOMETRY[board_id]
    return {"board": board_id, **spec, "safe_spacing_mil": 6.0, "edge_margin_mm": 0.8, "decoupling_max_mm": 3.5, "rf_keepout_policy": "NO_COMPONENTS|NO_WIRES|NO_POURS|NO_FILLS"}


def write_layout_manifest(output: str | Path) -> Path:
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({key: board_layout(key) for key in BOARD_GEOMETRY}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    print(write_layout_manifest("artifacts/eda_boundary_probe/034-cleanroom-refactor-and-aesthetics/pcb-layout-manifest.json"))
