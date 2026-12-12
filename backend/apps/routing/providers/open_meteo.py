"""Open-Meteo forecast provider with concurrent batching, caching, and horizon clamping (§3.4, §5)."""

from __future__ import annotations

from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from django.core.cache import cache

from apps.routing.domain.models import Coordinate, WeatherObservation
from apps.routing.providers.base import UpstreamServiceError
from apps.routing.providers.http_client import get_json_with_retry

CACHE_TTL_SECONDS = 30 * 60
BATCH_SIZE = 100
MAX_CONCURRENT_REQUESTS = 2


def _nearest_hour_utc(dt: datetime) -> datetime:
    utc = dt.astimezone(UTC) if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
    return (utc + timedelta(minutes=30)).replace(minute=0, second=0, microsecond=0)


def _cache_key(lat_r: float, lng_r: float, hour_utc: datetime, *, kind: str = "ckpt") -> str:
    return f"om:{kind}:v1:{lat_r:.2f}:{lng_r:.2f}:{hour_utc.strftime('%Y-%m-%dT%H:%M')}"


def _safe_float(arr: Sequence[Any], idx: int) -> float:
    if idx >= len(arr) or arr[idx] is None:
        return 0.0
    return float(arr[idx])


class OpenMeteoWeatherProvider:
    """Open-Meteo /v1/forecast client (no API key required; optional commercial key supported)."""

    BASE_URL = "https://api.open-meteo.com/v1/forecast"
    CUSTOMER_URL = "https://customer-api.open-meteo.com/v1/forecast"

    def __init__(
        self,
        *,
        forecast_days: int = 10,
        api_key: str = "",
        client: httpx.Client | None = None,
    ) -> None:
        self.forecast_days = forecast_days
        self.api_key = api_key.strip()
        self._client = client

    def _fetch_batch(
        self,
        coords: Sequence[tuple[float, float]],
        *,
        timezone_param: str,
        extra_params: dict[str, str | int],
    ) -> list[dict[str, Any]]:
        lat_str = ",".join(f"{lat:.3f}" for lat, _ in coords)
        lng_str = ",".join(f"{lng:.3f}" for _, lng in coords)
        params: dict[str, Any] = {
            "latitude": lat_str,
            "longitude": lng_str,
            "hourly": "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall",
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": timezone_param,
            **extra_params,
        }
        if self.api_key:
            params["apikey"] = self.api_key
        url = self.CUSTOMER_URL if self.api_key else self.BASE_URL
        if self._client is not None:
            payload = get_json_with_retry(
                self._client, url, params=params, provider_name="Open-Meteo"
            )
        else:
            with httpx.Client() as client:
                payload = get_json_with_retry(
                    client, url, params=params, provider_name="Open-Meteo"
                )

        if isinstance(payload, dict):
            if payload.get("error"):
                raise UpstreamServiceError(
                    f"Open-Meteo error: {payload.get('reason', 'unknown error')}"
                )
            return [payload]
        if isinstance(payload, list):
            return payload
        raise UpstreamServiceError("Unexpected response format from Open-Meteo.")

    def _parse_hourly_series(
        self,
        item: dict[str, Any],
    ) -> tuple[str, list[tuple[datetime, WeatherObservation]]]:
        tz_name = str(item.get("timezone") or "UTC")
        utc_offset_s = int(item.get("utc_offset_seconds") or 0)
        hourly = item.get("hourly") or {}
        times: list[str] = hourly.get("time") or []
        wind_arr = hourly.get("wind_speed_10m") or []
        gust_arr = hourly.get("wind_gusts_10m") or []
        rain_arr = hourly.get("rain") or []
        showers_arr = hourly.get("showers") or []
        snow_arr = hourly.get("snowfall") or []

        if not times:
            raise UpstreamServiceError("Open-Meteo returned empty hourly forecast.")

        series: list[tuple[datetime, WeatherObservation]] = []
        for idx, time_str in enumerate(times):
            local_naive = datetime.fromisoformat(time_str)
            utc_dt = (local_naive - timedelta(seconds=utc_offset_s)).replace(tzinfo=UTC)
            obs = WeatherObservation(
                wind_mph=round(_safe_float(wind_arr, idx), 2),
                gust_mph=round(_safe_float(gust_arr, idx), 2),
                rain_in_hr=round(_safe_float(rain_arr, idx) + _safe_float(showers_arr, idx), 3),
                snow_in_hr=round(_safe_float(snow_arr, idx), 3),
                forecast_hour=utc_dt.isoformat(),
                extrapolated=False,
                timezone=tz_name,
            )
            series.append((utc_dt, obs))
        return tz_name, series

    def get_checkpoint_weather(
        self,
        points: Sequence[tuple[Coordinate, datetime]],
    ) -> list[WeatherObservation]:
        if not points:
            return []

        results: dict[int, WeatherObservation] = {}
        missing_coords: dict[tuple[float, float], list[tuple[int, datetime]]] = {}

        for idx, (coord, eta_utc) in enumerate(points):
            lat_r = round(coord.lat, 2)
            lng_r = round(coord.lng, 2)
            target_hr = _nearest_hour_utc(eta_utc)
            cached: WeatherObservation | None = cache.get(_cache_key(lat_r, lng_r, target_hr))
            if cached is not None:
                results[idx] = cached
            else:
                missing_coords.setdefault((lat_r, lng_r), []).append((idx, eta_utc))

        if missing_coords:
            unique_locs = list(missing_coords.keys())
            batches = [
                unique_locs[i : i + BATCH_SIZE] for i in range(0, len(unique_locs), BATCH_SIZE)
            ]

            if len(batches) == 1 or self._client is not None:
                batch_responses = [
                    self._fetch_batch(
                        batch,
                        timezone_param="auto",
                        extra_params={"forecast_days": self.forecast_days},
                    )
                    for batch in batches
                ]
            else:
                with ThreadPoolExecutor(
                    max_workers=min(MAX_CONCURRENT_REQUESTS, len(batches))
                ) as pool:
                    batch_responses = list(
                        pool.map(
                            lambda b: self._fetch_batch(
                                b,
                                timezone_param="auto",
                                extra_params={"forecast_days": self.forecast_days},
                            ),
                            batches,
                        )
                    )

            flat_items = [item for group in batch_responses for item in group]
            if len(flat_items) != len(unique_locs):
                raise UpstreamServiceError("Open-Meteo returned mismatched coordinate count.")

            for loc_key, raw_item in zip(unique_locs, flat_items, strict=True):
                _, series = self._parse_hourly_series(raw_item)
                lat_r, lng_r = loc_key
                for hour_dt, obs in series:
                    cache.set(_cache_key(lat_r, lng_r, hour_dt), obs, timeout=CACHE_TTL_SECONDS)

                last_dt, last_obs = series[-1]
                first_dt, first_obs = series[0]
                hour_map = {dt: obs for dt, obs in series}

                for orig_idx, eta_utc in missing_coords[loc_key]:
                    target_hr = _nearest_hour_utc(eta_utc)
                    if target_hr in hour_map:
                        results[orig_idx] = hour_map[target_hr]
                    elif target_hr > last_dt:
                        results[orig_idx] = WeatherObservation(
                            wind_mph=last_obs.wind_mph,
                            gust_mph=last_obs.gust_mph,
                            rain_in_hr=last_obs.rain_in_hr,
                            snow_in_hr=last_obs.snow_in_hr,
                            forecast_hour=last_obs.forecast_hour,
                            extrapolated=True,
                            timezone=last_obs.timezone,
                        )
                    else:
                        results[orig_idx] = WeatherObservation(
                            wind_mph=first_obs.wind_mph,
                            gust_mph=first_obs.gust_mph,
                            rain_in_hr=first_obs.rain_in_hr,
                            snow_in_hr=first_obs.snow_in_hr,
                            forecast_hour=first_obs.forecast_hour,
                            extrapolated=True,
                            timezone=first_obs.timezone,
                        )

        return [results[i] for i in range(len(points))]

    def get_corridor_hourly_forecast(
        self,
        points: Sequence[Coordinate],
        start_hour_utc: datetime,
        hours: int = 49,
    ) -> list[list[WeatherObservation]]:
        if not points:
            return []

        base_utc = start_hour_utc.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
        end_utc = base_utc + timedelta(hours=hours - 1)
        target_hours = [base_utc + timedelta(hours=h) for h in range(hours)]

        all_series: dict[int, list[WeatherObservation]] = {}
        missing_indices: list[int] = []
        missing_coords: list[tuple[float, float]] = []

        for idx, pt in enumerate(points):
            lat_r = round(pt.lat, 2)
            lng_r = round(pt.lng, 2)
            cached_series: list[WeatherObservation] = []
            hit_all = True
            for hr in target_hours:
                cached: WeatherObservation | None = cache.get(
                    _cache_key(lat_r, lng_r, hr, kind="hm")
                )
                if cached is None:
                    hit_all = False
                    break
                cached_series.append(cached)
            if hit_all:
                all_series[idx] = cached_series
            else:
                missing_indices.append(idx)
                missing_coords.append((pt.lat, pt.lng))

        if missing_coords:
            batches = [
                missing_coords[i : i + BATCH_SIZE]
                for i in range(0, len(missing_coords), BATCH_SIZE)
            ]
            extra: dict[str, str | int] = {
                "start_hour": base_utc.strftime("%Y-%m-%dT%H:00"),
                "end_hour": end_utc.strftime("%Y-%m-%dT%H:00"),
            }

            if len(batches) == 1 or self._client is not None:
                batch_responses = [
                    self._fetch_batch(batch, timezone_param="UTC", extra_params=extra)
                    for batch in batches
                ]
            else:
                with ThreadPoolExecutor(
                    max_workers=min(MAX_CONCURRENT_REQUESTS, len(batches))
                ) as pool:
                    batch_responses = list(
                        pool.map(
                            lambda b: self._fetch_batch(
                                b, timezone_param="UTC", extra_params=extra
                            ),
                            batches,
                        )
                    )

            flat_items = [item for group in batch_responses for item in group]
            if len(flat_items) != len(missing_coords):
                raise UpstreamServiceError("Open-Meteo heatmap response count mismatch.")

            for orig_idx, raw_item in zip(missing_indices, flat_items, strict=True):
                pt = points[orig_idx]
                lat_r = round(pt.lat, 2)
                lng_r = round(pt.lng, 2)
                _, series = self._parse_hourly_series(raw_item)
                hour_map = {dt: obs for dt, obs in series}
                last_obs = series[-1][1]
                aligned: list[WeatherObservation] = []
                for target in target_hours:
                    if target in hour_map:
                        obs = hour_map[target]
                        cache.set(
                            _cache_key(lat_r, lng_r, target, kind="hm"),
                            obs,
                            timeout=CACHE_TTL_SECONDS,
                        )
                        aligned.append(obs)
                    else:
                        aligned.append(
                            WeatherObservation(
                                wind_mph=last_obs.wind_mph,
                                gust_mph=last_obs.gust_mph,
                                rain_in_hr=last_obs.rain_in_hr,
                                snow_in_hr=last_obs.snow_in_hr,
                                forecast_hour=last_obs.forecast_hour,
                                extrapolated=True,
                                timezone="UTC",
                            )
                        )
                all_series[orig_idx] = aligned

        return [all_series[i] for i in range(len(points))]
