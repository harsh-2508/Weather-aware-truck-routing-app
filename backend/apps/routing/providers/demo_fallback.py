"""Local-dev-only demo geocoding and routing fallback when MAPBOX_SECRET_TOKEN is unset."""

from __future__ import annotations

import math

from apps.routing.domain.geo import haversine_meters
from apps.routing.domain.models import Coordinate, GeocodedPlace, RawRoute

DEMO_PLACES: tuple[GeocodedPlace, ...] = (
    GeocodedPlace("demo-chi", "Chicago", "Chicago, Illinois, United States", 41.8781, -87.6298),
    GeocodedPlace("demo-den", "Denver", "Denver, Colorado, United States", 39.7392, -104.9903),
    GeocodedPlace("demo-dal", "Dallas", "Dallas, Texas, United States", 32.7767, -96.7970),
    GeocodedPlace("demo-atl", "Atlanta", "Atlanta, Georgia, United States", 33.7490, -84.3880),
    GeocodedPlace("demo-sea", "Seattle", "Seattle, Washington, United States", 47.6062, -122.3321),
    GeocodedPlace(
        "demo-slc", "Salt Lake City", "Salt Lake City, Utah, United States", 40.7608, -111.8910
    ),
    GeocodedPlace("demo-nyc", "New York", "New York, New York, United States", 40.7128, -74.0060),
    GeocodedPlace(
        "demo-la", "Los Angeles", "Los Angeles, California, United States", 34.0522, -118.2437
    ),
)


def _interpolate_waypoints(
    waypoints: list[Coordinate],
    points_per_leg: int = 24,
    speed_mph: float = 61.0,
) -> tuple[list[Coordinate], list[float], list[float]]:
    coords: list[Coordinate] = []
    for i in range(len(waypoints) - 1):
        a, b = waypoints[i], waypoints[i + 1]
        for step in range(points_per_leg):
            t = step / points_per_leg
            coords.append(
                Coordinate(
                    lat=round(a.lat + (b.lat - a.lat) * t, 5),
                    lng=round(a.lng + (b.lng - a.lng) * t, 5),
                )
            )
    coords.append(waypoints[-1])

    speed_mps = speed_mph * 1609.344 / 3600.0
    dists: list[float] = []
    durs: list[float] = []
    for i in range(len(coords) - 1):
        # Road-network tortuosity factor ~1.12 over straight line
        d = haversine_meters(coords[i], coords[i + 1]) * 1.12
        dists.append(d)
        durs.append(d / speed_mps)
    return coords, dists, durs


class DemoGeocodingProvider:
    """Matches major US cities locally when MAPBOX_SECRET_TOKEN is not configured in DEBUG."""

    def autocomplete(self, query: str, limit: int = 5) -> list[GeocodedPlace]:
        q = query.strip().lower()
        if not q:
            return []
        matches = [p for p in DEMO_PLACES if q in p.full_name.lower() or q in p.name.lower()]
        return (matches or list(DEMO_PLACES))[:limit]


class DemoRoutingProvider:
    """Generates 3 realistic bowed alternative corridors when MAPBOX_SECRET_TOKEN is unset in DEBUG."""

    def get_routes(
        self,
        origin: Coordinate,
        destination: Coordinate,
    ) -> tuple[list[RawRoute], list[str]]:
        mid_lat = (origin.lat + destination.lat) / 2.0
        mid_lng = (origin.lng + destination.lng) / 2.0
        span = max(1.0, math.hypot(destination.lat - origin.lat, destination.lng - origin.lng))

        # Perpendicular unit vector for alternative corridor arcs
        dlat = destination.lat - origin.lat
        dlng = destination.lng - origin.lng
        norm = max(1e-6, math.hypot(dlat, dlng))
        perp_lat = -dlng / norm
        perp_lng = dlat / norm

        configs = [
            ("demo-a", "I-80 / Direct Corridor (Demo)", 0.04 * span, 62.5),
            ("demo-b", "I-70 / Southern Bypass (Demo)", -0.14 * span, 59.0),
            ("demo-c", "I-90 / Northern Alternative (Demo)", 0.16 * span, 57.5),
        ]
        routes: list[RawRoute] = []
        for route_id, via, offset, speed in configs:
            arc = Coordinate(
                lat=max(-80.0, min(80.0, mid_lat + perp_lat * offset)),
                lng=mid_lng + perp_lng * offset,
            )
            coords, dists, durs = _interpolate_waypoints(
                [origin, arc, destination], speed_mph=speed
            )
            routes.append(
                RawRoute(
                    id=route_id,
                    via=via,
                    coordinates=coords,
                    segment_distances_m=dists,
                    segment_durations_s=durs,
                    total_distance_m=sum(dists),
                    total_duration_s=sum(durs),
                )
            )
        warnings = [
            "Demo routing active (MAPBOX_SECRET_TOKEN is not set). "
            "Add MAPBOX_SECRET_TOKEN in backend/.env for real road geometry."
        ]
        return routes, warnings
