"""Mapbox Geocoding v6 and Directions v5 provider implementations."""

from __future__ import annotations

import hashlib
from typing import Any

import httpx

from apps.routing.domain.geo import are_routes_duplicate, extract_via_summary
from apps.routing.domain.models import Coordinate, GeocodedPlace, RawRoute
from apps.routing.providers.base import UpstreamServiceError
from apps.routing.providers.http_client import get_json_with_retry


class MapboxGeocodingProvider:
    """Forward autocomplete via Mapbox Geocoding API v6."""

    BASE_URL = "https://api.mapbox.com/search/geocode/v6/forward"

    def __init__(self, access_token: str, client: httpx.Client | None = None) -> None:
        self.access_token = access_token
        self._client = client

    def autocomplete(self, query: str, limit: int = 5) -> list[GeocodedPlace]:
        if not query.strip():
            return []
        params = {
            "q": query.strip(),
            "autocomplete": "true",
            "limit": limit,
            "country": "US,CA",
            "language": "en",
            "access_token": self.access_token,
        }
        if self._client is not None:
            payload = get_json_with_retry(
                self._client, self.BASE_URL, params=params, provider_name="Mapbox Geocoding"
            )
        else:
            with httpx.Client() as client:
                payload = get_json_with_retry(
                    client, self.BASE_URL, params=params, provider_name="Mapbox Geocoding"
                )

        features = payload.get("features") or []
        places: list[GeocodedPlace] = []
        for idx, feat in enumerate(features):
            geom = feat.get("geometry") or {}
            coords = geom.get("coordinates") or []
            if len(coords) < 2:
                continue
            props = feat.get("properties") or {}
            name = str(props.get("name_preferred") or props.get("name") or query)
            full_name = str(props.get("full_address") or props.get("place_formatted") or f"{name}")
            places.append(
                GeocodedPlace(
                    id=str(props.get("mapbox_id") or feat.get("id") or f"mb-{idx}"),
                    name=name,
                    full_name=full_name,
                    lng=float(coords[0]),
                    lat=float(coords[1]),
                )
            )
        return places


class MapboxRoutingProvider:
    """Directions v5 client with diversity fallback (exclude=toll, exclude=ferry) and dedupe."""

    BASE_URL = "https://api.mapbox.com/directions/v5/mapbox/driving"

    def __init__(self, access_token: str, client: httpx.Client | None = None) -> None:
        self.access_token = access_token
        self._client = client

    def _fetch_directions(
        self,
        client: httpx.Client,
        origin: Coordinate,
        destination: Coordinate,
        *,
        exclude: str | None = None,
    ) -> list[RawRoute]:
        coords_path = (
            f"{origin.lng:.6f},{origin.lat:.6f};{destination.lng:.6f},{destination.lat:.6f}"
        )
        url = f"{self.BASE_URL}/{coords_path}"
        params: dict[str, Any] = {
            "alternatives": "true",
            "overview": "full",
            "geometries": "geojson",
            "annotations": "distance,duration",
            "access_token": self.access_token,
        }
        if exclude:
            params["exclude"] = exclude

        payload = get_json_with_retry(client, url, params=params, provider_name="Mapbox Directions")
        if payload.get("code") not in (None, "Ok"):
            raise UpstreamServiceError(
                f"Mapbox Directions returned code {payload.get('code')}: "
                f"{payload.get('message', 'No route found')}"
            )

        routes: list[RawRoute] = []
        for idx, raw in enumerate(payload.get("routes") or []):
            geom = raw.get("geometry") or {}
            raw_coords = geom.get("coordinates") or []
            if len(raw_coords) < 2:
                continue
            coords = [Coordinate(lat=float(c[1]), lng=float(c[0])) for c in raw_coords]

            distances_m: list[float] = []
            durations_s: list[float] = []
            summaries: list[str] = []
            for leg in raw.get("legs") or []:
                ann = leg.get("annotation") or {}
                distances_m.extend(float(x) for x in (ann.get("distance") or []))
                durations_s.extend(float(x) for x in (ann.get("duration") or []))
                if leg.get("summary"):
                    summaries.append(str(leg["summary"]))

            expected_segs = len(coords) - 1
            if len(distances_m) != expected_segs or len(durations_s) != expected_segs:
                raise UpstreamServiceError(
                    "Mapbox Directions annotation lengths did not align with route geometry."
                )

            via = extract_via_summary(", ".join(summaries))
            sig = f"{via}:{round(float(raw.get('distance', 0.0)), 1)}:{idx}:{exclude or 'base'}"
            route_id = hashlib.sha1(sig.encode("utf-8")).hexdigest()[:12]

            routes.append(
                RawRoute(
                    id=route_id,
                    via=via,
                    coordinates=coords,
                    segment_distances_m=distances_m,
                    segment_durations_s=durations_s,
                    total_distance_m=float(raw.get("distance") or sum(distances_m)),
                    total_duration_s=float(raw.get("duration") or sum(durations_s)),
                )
            )
        return routes

    def _collect_distinct(
        self,
        distinct: list[RawRoute],
        candidates: list[RawRoute],
        max_routes: int = 3,
    ) -> None:
        for cand in candidates:
            if len(distinct) >= max_routes:
                return
            if not any(
                are_routes_duplicate(cand.coordinates, existing.coordinates)
                for existing in distinct
            ):
                distinct.append(cand)

    def get_routes(
        self,
        origin: Coordinate,
        destination: Coordinate,
    ) -> tuple[list[RawRoute], list[str]]:
        warnings: list[str] = []
        distinct: list[RawRoute] = []

        def run(client: httpx.Client) -> None:
            primary = self._fetch_directions(client, origin, destination)
            self._collect_distinct(distinct, primary)

            for exclude_opt in ("toll", "ferry"):
                if len(distinct) >= 3:
                    break
                try:
                    extra = self._fetch_directions(client, origin, destination, exclude=exclude_opt)
                    self._collect_distinct(distinct, extra)
                except UpstreamServiceError:
                    continue

        if self._client is not None:
            run(self._client)
        else:
            with httpx.Client() as client:
                run(client)

        if not distinct:
            raise UpstreamServiceError("No drivable routes found between origin and destination.")

        if len(distinct) < 3:
            warnings.append(
                f"Only {len(distinct)} distinct route(s) found between origin and destination."
            )
        return distinct, warnings
