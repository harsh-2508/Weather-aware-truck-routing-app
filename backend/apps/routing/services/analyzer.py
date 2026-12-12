"""Trip analysis and lazy corridor heatmap orchestration services."""

from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.utils import timezone

from apps.routing.api.exceptions import ApiError
from apps.routing.domain.checkpoint import build_checkpoints
from apps.routing.domain.geo import METERS_PER_MILE, simplify_polyline
from apps.routing.domain.heatmap_grid import generate_corridor_grid
from apps.routing.domain.models import (
    AnalyzedRoute,
    Checkpoint,
    Coordinate,
    RawRoute,
)
from apps.routing.domain.recommendation import recommend_routes
from apps.routing.domain.risk import classify_checkpoint_risk
from apps.routing.domain.summary import build_risk_segments, compute_route_summary
from apps.routing.models import AnalysisRecord
from apps.routing.providers.base import RoutingProvider, WeatherProvider

ROUTE_LABELS = ("Route A", "Route B", "Route C")


def _format_local_iso(dt_utc: datetime, tz_name: str) -> str:
    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        tz = ZoneInfo("UTC")
    return dt_utc.astimezone(tz).isoformat()


def _serialize_checkpoint(cp: Checkpoint) -> dict[str, Any]:
    assert cp.weather is not None and cp.risk is not None
    return {
        "index": cp.index,
        "mile": round(cp.mile, 2),
        "lat": round(cp.lat, 5),
        "lng": round(cp.lng, 5),
        "eta_utc": cp.eta_utc.isoformat(),
        "eta_local": cp.eta_local,
        "tz": cp.timezone,
        "weather": {
            "wind_mph": cp.weather.wind_mph,
            "gust_mph": cp.weather.gust_mph,
            "rain_in_hr": cp.weather.rain_in_hr,
            "snow_in_hr": cp.weather.snow_in_hr,
            "forecast_hour": cp.weather.forecast_hour,
            "extrapolated": cp.weather.extrapolated,
        },
        "risk": {
            "level": int(cp.risk.level),
            "level_name": cp.risk.level_name,
            "wind_level": int(cp.risk.wind_level),
            "rain_level": int(cp.risk.rain_level),
            "snow_level": int(cp.risk.snow_level),
            "load_adjusted": cp.risk.load_adjusted,
            "driving_condition": cp.risk.driving_condition,
            "reasons": list(cp.risk.reasons),
        },
    }


def _serialize_route(route: AnalyzedRoute) -> dict[str, Any]:
    return {
        "id": route.id,
        "label": route.label,
        "via": route.via,
        "distance_mi": round(route.distance_mi, 2),
        "duration_s": round(route.duration_s, 1),
        "depart_utc": route.depart_utc.isoformat(),
        "arrive_utc": route.arrive_utc.isoformat(),
        "depart_local": route.depart_local,
        "arrive_local": route.arrive_local,
        "geometry": {
            "type": "LineString",
            "coordinates": route.geometry_coords,
        },
        "risk_segments": {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {
                        "level": seg.level,
                        "level_name": seg.level_name,
                    },
                    "geometry": {
                        "type": "LineString",
                        "coordinates": seg.coordinates,
                    },
                }
                for seg in route.risk_segments
            ],
        },
        "summary": {
            "miles_by_level": route.summary.miles_by_level,
            "avg_risk": route.summary.avg_risk,
            "max_risk": route.summary.max_risk,
            "max_risk_name": route.summary.max_risk_name,
            "checkpoint_counts": route.summary.checkpoint_counts,
            "worst_checkpoint_index": route.summary.worst_checkpoint_index,
            "worst_checkpoint_mile": route.summary.worst_checkpoint_mile,
            "worst_condition": route.summary.worst_condition,
            "has_no_travel": route.summary.has_no_travel,
            "distance_mi": route.summary.distance_mi,
            "duration_s": route.summary.duration_s,
            "depart_local": route.summary.depart_local,
            "arrive_local": route.summary.arrive_local,
        },
        "checkpoints": [_serialize_checkpoint(cp) for cp in route.checkpoints],
    }


def analyze_trip(
    *,
    origin: Coordinate,
    destination: Coordinate,
    origin_label: str,
    destination_label: str,
    departure_utc: datetime,
    load_weight_lb: int,
    interval_mi: int,
    routing_provider: RoutingProvider,
    weather_provider: WeatherProvider,
    weather_scenario: str | None = None,
) -> dict[str, Any]:
    """Execute full route discovery, checkpoint weather scoring, recommendation, and persistence."""
    dep_utc = (
        departure_utc.astimezone(UTC)
        if departure_utc.tzinfo is not None
        else departure_utc.replace(tzinfo=UTC)
    )

    raw_routes, route_warnings = routing_provider.get_routes(origin, destination)
    warnings = list(route_warnings)

    prepared: list[tuple[RawRoute, list[Checkpoint], list[float]]] = []
    batch_queries: list[tuple[Coordinate, datetime]] = []
    slice_bounds: list[tuple[int, int]] = []

    for raw in raw_routes[:3]:
        checkpoints, cum_dist_mi = build_checkpoints(
            coords=raw.coordinates,
            segment_distances_m=raw.segment_distances_m,
            segment_durations_s=raw.segment_durations_s,
            departure_utc=dep_utc,
            interval_mi=interval_mi,
        )
        start_idx = len(batch_queries)
        for cp in checkpoints:
            batch_queries.append((Coordinate(lat=cp.lat, lng=cp.lng), cp.eta_utc))
        end_idx = len(batch_queries)
        prepared.append((raw, checkpoints, cum_dist_mi))
        slice_bounds.append((start_idx, end_idx))

    observations = weather_provider.get_checkpoint_weather(batch_queries)
    if getattr(weather_provider, "used_fallback", False):
        warnings.append(
            "Open-Meteo shared IP rate limit reached; live forecast served via MET Norway fallback."
        )
    any_extrapolated = False

    analyzed_routes: list[AnalyzedRoute] = []
    corridor_geometries: list[list[list[float]]] = []

    for route_idx, ((raw, checkpoints, cum_dist_mi), (s_idx, e_idx)) in enumerate(
        zip(prepared, slice_bounds, strict=True)
    ):
        route_obs = observations[s_idx:e_idx]
        for cp, obs in zip(checkpoints, route_obs, strict=True):
            cp.weather = obs
            cp.timezone = obs.timezone
            cp.eta_local = _format_local_iso(cp.eta_utc, obs.timezone)
            cp.risk = classify_checkpoint_risk(
                wind_mph=obs.wind_mph,
                rain_in_hr=obs.rain_in_hr,
                snow_in_hr=obs.snow_in_hr,
                load_weight_lb=load_weight_lb,
            )
            if obs.extrapolated:
                any_extrapolated = True

        total_mi = cum_dist_mi[-1] if cum_dist_mi else (raw.total_distance_m / METERS_PER_MILE)
        total_dur_s = raw.total_duration_s
        depart_cp = checkpoints[0]
        arrive_cp = checkpoints[-1]

        simplified = simplify_polyline(raw.coordinates, max_points=3000)
        geom_coords = [[round(c.lng, 5), round(c.lat, 5)] for c in simplified]
        corridor_geometries.append(geom_coords)

        risk_segments = build_risk_segments(
            coords=raw.coordinates,
            cum_dist_mi=cum_dist_mi,
            checkpoints=checkpoints,
            total_distance_mi=total_mi,
        )
        summary = compute_route_summary(
            checkpoints=checkpoints,
            total_distance_mi=total_mi,
            duration_s=total_dur_s,
            depart_utc=depart_cp.eta_utc,
            arrive_utc=arrive_cp.eta_utc,
            depart_local=depart_cp.eta_local,
            arrive_local=arrive_cp.eta_local,
        )
        label = (
            ROUTE_LABELS[route_idx] if route_idx < len(ROUTE_LABELS) else f"Route {route_idx + 1}"
        )
        analyzed_routes.append(
            AnalyzedRoute(
                id=raw.id,
                label=label,
                via=raw.via,
                distance_mi=total_mi,
                duration_s=total_dur_s,
                depart_utc=depart_cp.eta_utc,
                arrive_utc=arrive_cp.eta_utc,
                depart_local=depart_cp.eta_local,
                arrive_local=arrive_cp.eta_local,
                geometry_coords=geom_coords,
                risk_segments=risk_segments,
                summary=summary,
                checkpoints=checkpoints,
            )
        )

    if any_extrapolated:
        warnings.append(
            "One or more checkpoint ETAs fall beyond the forecast horizon; "
            "the latest available forecast hour was used and marked extrapolated."
        )

    recommendation = recommend_routes(analyzed_routes)

    # Clean up expired persisted analyses lazily
    AnalysisRecord.objects.filter(expires_at__lt=timezone.now()).delete()

    payload: dict[str, Any] = {
        "origin": {"label": origin_label, "lat": origin.lat, "lng": origin.lng},
        "destination": {"label": destination_label, "lat": destination.lat, "lng": destination.lng},
        "departure_utc": dep_utc.isoformat(),
        "load_weight_lb": load_weight_lb,
        "interval_mi": interval_mi,
        "scenario_active": bool(weather_scenario),
        "weather_scenario": weather_scenario,
        "routes": [_serialize_route(r) for r in analyzed_routes],
        "recommendation": {
            "recommended_route_id": recommendation.recommended_route_id,
            "recommended_label": recommendation.recommended_label,
            "status": recommendation.status,
            "reason": recommendation.reason,
            "message": recommendation.message,
            "ranking": [asdict(entry) for entry in recommendation.ranking],
        },
        "warnings": warnings,
    }

    record = AnalysisRecord.objects.create(
        load_weight_lb=load_weight_lb,
        departure_utc=dep_utc,
        response_json=payload,
        heatmap_context_json={"route_geometries": corridor_geometries},
    )
    payload["analysis_id"] = str(record.id)
    record.response_json = payload
    record.save(update_fields=["response_json"])
    return payload


def get_or_build_heatmap(
    *,
    analysis_id: UUID,
    weather_provider: WeatherProvider,
    weather_scenario: str | None = None,
) -> dict[str, Any]:
    """Lazily compute and cache the 0-48h corridor heatmap for a persisted analysis."""
    try:
        record = AnalysisRecord.objects.get(pk=analysis_id)
    except AnalysisRecord.DoesNotExist as exc:
        raise ApiError(
            code="analysis_not_found",
            message="Analysis not found.",
            http_status=404,
        ) from exc

    if record.is_expired():
        record.delete()
        raise ApiError(
            code="analysis_expired",
            message="Analysis has expired (24h retention).",
            http_status=404,
        )

    if record.heatmap_cache_json is not None:
        return dict(record.heatmap_cache_json)

    raw_geoms: list[list[list[float]]] = record.heatmap_context_json.get("route_geometries") or []
    route_coords = [
        [Coordinate(lat=float(pt[1]), lng=float(pt[0])) for pt in geom] for geom in raw_geoms
    ]
    grid_points = generate_corridor_grid(
        route_geometries=route_coords,
        buffer_mi=25.0,
        initial_spacing_mi=15.0,
        max_points=240,
    )

    base_time = record.departure_utc.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    hours = 49
    hourly_series = weather_provider.get_corridor_hourly_forecast(
        grid_points,
        start_hour_utc=base_time,
        hours=hours,
    )

    points_payload: list[dict[str, Any]] = []
    for pt, obs_list in zip(grid_points, hourly_series, strict=True):
        levels: list[int] = []
        wind: list[float] = []
        rain: list[float] = []
        snow: list[float] = []
        for obs in obs_list:
            risk = classify_checkpoint_risk(
                wind_mph=obs.wind_mph,
                rain_in_hr=obs.rain_in_hr,
                snow_in_hr=obs.snow_in_hr,
                load_weight_lb=record.load_weight_lb,
            )
            levels.append(int(risk.level))
            wind.append(round(obs.wind_mph, 2))
            rain.append(round(obs.rain_in_hr, 2))
            snow.append(round(obs.snow_in_hr, 2))

        points_payload.append(
            {
                "lat": round(pt.lat, 4),
                "lng": round(pt.lng, 4),
                "levels": levels,
                "wind": wind,
                "rain": rain,
                "snow": snow,
            }
        )

    heatmap_payload: dict[str, Any] = {
        "analysis_id": str(record.id),
        "base_time": base_time.isoformat(),
        "hours": hours,
        "point_count": len(points_payload),
        "scenario_active": bool(weather_scenario),
        "weather_scenario": weather_scenario,
        "points": points_payload,
    }
    record.heatmap_cache_json = heatmap_payload
    record.save(update_fields=["heatmap_cache_json"])
    return heatmap_payload
