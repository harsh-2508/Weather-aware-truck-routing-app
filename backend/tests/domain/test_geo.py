"""Unit tests for pure geo helpers: haversine, dedupe, and RDP simplification."""

from apps.routing.domain.geo import (
    are_routes_duplicate,
    haversine_meters,
    haversine_miles,
    simplify_polyline,
)
from apps.routing.domain.models import Coordinate


def test_haversine_known_distance() -> None:
    chicago = Coordinate(lat=41.8781, lng=-87.6298)
    denver = Coordinate(lat=39.7392, lng=-104.9903)
    miles = haversine_miles(chicago, denver)
    assert 910 < miles < 930
    assert abs(haversine_meters(chicago, chicago)) < 1e-6


def test_are_routes_duplicate_threshold() -> None:
    base = [Coordinate(lat=40.0, lng=-90.0 + i * 0.01) for i in range(20)]
    # Shift by ~50 meters (well within 200 m)
    near_copy = [Coordinate(lat=c.lat + 0.0004, lng=c.lng) for c in base]
    assert are_routes_duplicate(base, near_copy) is True

    # Diverge 5 of 20 vertices (only 75% overlap -> distinct)
    divergent = [
        Coordinate(lat=c.lat + (0.05 if i >= 15 else 0.0), lng=c.lng) for i, c in enumerate(base)
    ]
    assert are_routes_duplicate(base, divergent) is False


def test_simplify_polyline_caps_point_count_and_preserves_endpoints() -> None:
    coords = [Coordinate(lat=40.0 + (i % 2) * 0.0005, lng=-90.0 + i * 0.001) for i in range(5000)]
    simplified = simplify_polyline(coords, max_points=3000)
    assert len(simplified) <= 3000
    assert simplified[0] == coords[0]
    assert simplified[-1] == coords[-1]
