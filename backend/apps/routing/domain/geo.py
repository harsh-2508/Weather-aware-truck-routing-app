"""Pure geometric utilities: haversine, dedupe, polyline simplification, and via labels."""

from __future__ import annotations

import heapq
import math
from collections.abc import Sequence

from apps.routing.domain.models import Coordinate

EARTH_RADIUS_M = 6_371_000.0
METERS_PER_MILE = 1609.344


def haversine_meters(a: Coordinate, b: Coordinate) -> float:
    """Great-circle distance between two coordinates in meters."""
    lat1 = math.radians(a.lat)
    lat2 = math.radians(b.lat)
    dlat = lat2 - lat1
    dlng = math.radians(b.lng - a.lng)
    sin_dlat = math.sin(dlat / 2.0)
    sin_dlng = math.sin(dlng / 2.0)
    h = sin_dlat * sin_dlat + math.cos(lat1) * math.cos(lat2) * sin_dlng * sin_dlng
    return 2.0 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def haversine_miles(a: Coordinate, b: Coordinate) -> float:
    """Great-circle distance between two coordinates in miles."""
    return haversine_meters(a, b) / METERS_PER_MILE


def interpolate_coord(a: Coordinate, b: Coordinate, fraction: float) -> Coordinate:
    """Linearly interpolate a coordinate along a short segment."""
    t = max(0.0, min(1.0, fraction))
    return Coordinate(
        lat=a.lat + (b.lat - a.lat) * t,
        lng=a.lng + (b.lng - a.lng) * t,
    )


def _fraction_within_threshold(
    source: Sequence[Coordinate],
    target: Sequence[Coordinate],
    threshold_m: float,
) -> float:
    if not source or not target:
        return 0.0
    mid_lat = sum(c.lat for c in target) / len(target)
    dlat = threshold_m / 111_320.0
    dlng = threshold_m / (111_320.0 * max(math.cos(math.radians(mid_lat)), 0.1))

    grid: dict[tuple[int, int], list[Coordinate]] = {}
    for pt in target:
        cell = (int(math.floor(pt.lat / dlat)), int(math.floor(pt.lng / dlng)))
        grid.setdefault(cell, []).append(pt)

    matched = 0
    for pt in source:
        cy = int(math.floor(pt.lat / dlat))
        cx = int(math.floor(pt.lng / dlng))
        found = False
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                for candidate in grid.get((cy + dy, cx + dx), ()):
                    if haversine_meters(pt, candidate) <= threshold_m:
                        found = True
                        break
                if found:
                    break
            if found:
                break
        if found:
            matched += 1
    return matched / len(source)


def are_routes_duplicate(
    route_a: Sequence[Coordinate],
    route_b: Sequence[Coordinate],
    threshold_m: float = 200.0,
    overlap_ratio: float = 0.90,
) -> bool:
    """Return True if >=90% of either route's vertices lie within ~200 m of the other."""
    return (
        _fraction_within_threshold(route_a, route_b, threshold_m) >= overlap_ratio
        or _fraction_within_threshold(route_b, route_a, threshold_m) >= overlap_ratio
    )


def _triangle_area(a: Coordinate, b: Coordinate, c: Coordinate) -> float:
    return abs((a.lng - c.lng) * (b.lat - a.lat) - (a.lng - b.lng) * (c.lat - a.lat)) * 0.5


def simplify_polyline(coords: Sequence[Coordinate], max_points: int = 3000) -> list[Coordinate]:
    """Simplify polyline to <= max_points in O(N log N) using Visvalingam-Whyatt."""
    n = len(coords)
    if n <= max_points or n <= 2:
        return list(coords)
    if max_points <= 2:
        return [coords[0], coords[-1]]

    prev_idx = [i - 1 for i in range(n)]
    next_idx = [i + 1 for i in range(n)]
    removed = [False] * n
    areas = [0.0] * n
    heap: list[tuple[float, int]] = []

    for i in range(1, n - 1):
        area = _triangle_area(coords[i - 1], coords[i], coords[i + 1])
        areas[i] = area
        heapq.heappush(heap, (area, i))

    remaining = n
    while remaining > max_points and heap:
        area, idx = heapq.heappop(heap)
        if removed[idx] or area != areas[idx]:
            continue
        removed[idx] = True
        remaining -= 1

        left = prev_idx[idx]
        right = next_idx[idx]
        next_idx[left] = right
        prev_idx[right] = left

        if left > 0 and not removed[left]:
            new_area = max(
                area, _triangle_area(coords[prev_idx[left]], coords[left], coords[right])
            )
            areas[left] = new_area
            heapq.heappush(heap, (new_area, left))
        if right < n - 1 and not removed[right]:
            new_area = max(
                area, _triangle_area(coords[left], coords[right], coords[next_idx[right]])
            )
            areas[right] = new_area
            heapq.heappush(heap, (new_area, right))

    return [coords[i] for i in range(n) if not removed[i]]


def extract_via_summary(leg_summary: str, fallback: str = "Primary highway") -> str:
    """Clean provider leg summary into a concise 'via' label."""
    cleaned = ", ".join(part.strip() for part in leg_summary.split(",") if part.strip())
    return cleaned or fallback
