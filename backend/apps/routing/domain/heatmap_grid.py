"""Corridor-buffered regular grid generator for the 0-48h weather heatmap (§5)."""

from __future__ import annotations

import math
from collections.abc import Sequence

from apps.routing.domain.models import Coordinate


def _sample_route_for_distance(
    coords: Sequence[Coordinate],
    max_samples: int = 250,
) -> list[Coordinate]:
    if len(coords) <= max_samples:
        return list(coords)
    step = max(1, len(coords) // max_samples)
    sampled = list(coords[::step])
    if sampled[-1] != coords[-1]:
        sampled.append(coords[-1])
    return sampled


def _point_to_segment_miles_approx(
    p: Coordinate,
    a: Coordinate,
    b: Coordinate,
    cos_lat: float,
) -> float:
    px = p.lng * 69.0 * cos_lat
    py = p.lat * 69.0
    ax = a.lng * 69.0 * cos_lat
    ay = a.lat * 69.0
    bx = b.lng * 69.0 * cos_lat
    by = b.lat * 69.0

    dx = bx - ax
    dy = by - ay
    if dx == 0.0 and dy == 0.0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _min_distance_to_routes_miles(
    p: Coordinate,
    sampled_routes: Sequence[Sequence[Coordinate]],
    cos_lat: float,
) -> float:
    best = float("inf")
    for route in sampled_routes:
        if len(route) == 1:
            best = min(
                best,
                _point_to_segment_miles_approx(p, route[0], route[0], cos_lat),
            )
            continue
        for i in range(len(route) - 1):
            dist = _point_to_segment_miles_approx(p, route[i], route[i + 1], cos_lat)
            if dist < best:
                best = dist
    return best


def generate_corridor_grid(
    route_geometries: Sequence[Sequence[Coordinate]],
    buffer_mi: float = 25.0,
    initial_spacing_mi: float = 15.0,
    max_points: int = 400,
) -> list[Coordinate]:
    """Generate a regular grid inside the ~25-mi buffered corridor, bounded to <= max_points."""
    sampled_routes = [_sample_route_for_distance(g) for g in route_geometries if g]
    all_pts = [pt for route in sampled_routes for pt in route]
    if not all_pts:
        return []

    min_lat = min(p.lat for p in all_pts)
    max_lat = max(p.lat for p in all_pts)
    min_lng = min(p.lng for p in all_pts)
    max_lng = max(p.lng for p in all_pts)
    mid_lat = (min_lat + max_lat) / 2.0
    cos_lat = max(math.cos(math.radians(mid_lat)), 0.2)

    lat_pad = buffer_mi / 69.0
    lng_pad = buffer_mi / (69.0 * cos_lat)

    lat_lo = max(-85.0, min_lat - lat_pad)
    lat_hi = min(85.0, max_lat + lat_pad)
    lng_lo = min_lng - lng_pad
    lng_hi = max_lng + lng_pad

    spacing_mi = initial_spacing_mi
    points: list[Coordinate] = []

    for _ in range(25):
        lat_step = spacing_mi / 69.0
        lng_step = spacing_mi / (69.0 * cos_lat)

        candidates: list[Coordinate] = []
        lat = lat_lo
        while lat <= lat_hi + 1e-9:
            lng = lng_lo
            while lng <= lng_hi + 1e-9:
                pt = Coordinate(lat=round(lat, 4), lng=round(lng, 4))
                if _min_distance_to_routes_miles(pt, sampled_routes, cos_lat) <= buffer_mi:
                    candidates.append(pt)
                lng += lng_step
            lat += lat_step

        if len(candidates) <= max_points:
            points = candidates
            break
        scale = max(1.12, math.sqrt(len(candidates) / max_points) * 1.05)
        spacing_mi *= scale
    else:
        points = candidates[:max_points]

    return points
