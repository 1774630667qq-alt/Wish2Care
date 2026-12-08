from __future__ import annotations
import math
from collections import deque
from typing import Any, Iterable
from shapely.geometry import LineString, Polygon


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

def route_around_polygons(start: tuple[float, float], goal: tuple[float, float], obstacles: Iterable[Iterable[tuple[float, float]]]) -> list[tuple[int, int]]:
    """Route on an integer orthogonal grid while rejecting obstacle crossings."""
    polygons = [Polygon(points) for points in obstacles]
    blocked: set[tuple[int, int]] = set()
    for polygon in polygons:
        minx, miny, maxx, maxy = polygon.bounds
        for x in range(math.floor(minx) - 1, math.ceil(maxx) + 2):
            for y in range(math.floor(miny) - 1, math.ceil(maxy) + 2):
                if polygon.covers(Polygon([(x, y), (x + .01, y), (x + .01, y + .01), (x, y + .01)])): blocked.add((x, y))
    path = orthogonal_astar((round(start[0]), round(start[1])), (round(goal[0]), round(goal[1])), blocked)
    if path and any(LineString(path[i:i + 2]).crosses(polygon) for polygon in polygons for i in range(len(path) - 1)): return []
    return path


def route_orthogonal(start, goal, obstacles=None):
    return orthogonal_astar(start, goal, obstacles)
