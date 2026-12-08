from __future__ import annotations
from collections import deque
from typing import Any, Iterable


def layout_zones(zones: Iterable[dict[str, Any]], *, width: float = 100, height: float = 70) -> list[dict[str, Any]]:
    zones = list(zones)
    cols = max(1, round(len(zones) ** 0.5))
    cell_w, cell_h = width / cols, height / max(1, (len(zones) + cols - 1) // cols)
    return [{**zone, "x_mm": (i % cols) * cell_w + 1, "y_mm": (i // cols) * cell_h + 1, "width_mm": cell_w - 2, "height_mm": cell_h - 2} for i, zone in enumerate(zones)]


def orthogonal_astar(start: tuple[int, int], goal: tuple[int, int], obstacles: set[tuple[int, int]] | None = None) -> list[tuple[int, int]]:
    obstacles = obstacles or set()
    queue = deque([start]); previous = {start: None}
    while queue:
        point = queue.popleft()
        if point == goal:
            path = []
            while point is not None:
                path.append(point); point = previous[point]
            return path[::-1]
        for step in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nxt = (point[0] + step[0], point[1] + step[1])
            if nxt not in obstacles and nxt not in previous and -1000 <= nxt[0] <= 1000 and -1000 <= nxt[1] <= 1000:
                previous[nxt] = point; queue.append(nxt)
    return []


def route_orthogonal(start, goal, obstacles=None):
    return orthogonal_astar(start, goal, obstacles)
