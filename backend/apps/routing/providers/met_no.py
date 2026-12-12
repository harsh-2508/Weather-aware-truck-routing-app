"""MET Norway Locationforecast 2.0 real-weather fallback when Open-Meteo 429s on shared IPs."""

from __future__ import annotations

from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from django.core.cache import cache

from apps.routing.domain.models import Coordinate, WeatherObservation
from apps.routing.providers.base import UpstreamServiceError, WeatherProvider
from apps.routing.providers.http_client import get_json_with_retry

MPS_TO_MPH = 2.2369362920544
MM_TO_INCH = 1.0 / 25.4
CACHE_TTL_SECONDS = 30 * 60
USER_AGENT = "RouteWeather/1.0 (https://github.com/routeweather)"


def _approx_us_timezone(lat: float, lng: float) -> str:
    if 24.0 <= lat <= 50.0 and -130.0 <= lng <= -65.0:
        if lng > -85.5:
            return "America/New_York"
        if lng > -102.0:
            return "America/Chicago"
        if lng > -115.0:
            return "America/Denver"
        return "America/Los_Angeles"
    return "UTC"


def _snap_coord(coord: Coordinate, step_deg: float) -> tuple[float, float]:
    lat_s = round(round(coord.lat / step_deg) * step_deg, 2)
    lng_s = round(round(coord.lng / step_deg) * step_deg, 2)
    return lat_s, lng_s


def _parse_met_timeseries(
    payload: dict[str, Any],
    tz_name: str,
) -> list[tuple[datetime, WeatherObservation]]:
    props = payload.get("properties") or {}
    timeseries = props.get("timeseries") or []
    if not timeseries:
        raise UpstreamServiceError("MET Norway returned empty timeseries.")

    parsed: list[tuple[datetime, WeatherObservation]] = []
    for entry in timeseries:
        ts_str = str(entry.get("time", "")).replace("Z", "+00:00")
        dt_utc = datetime.fromisoformat(ts_str).astimezone(UTC)
        data = entry.get("data") or {}
        instant = (data.get("instant") or {}).get("details") or {}
        wind_mps = float(instant.get("wind_speed") or 0.0)
        wind_mph = round(wind_mps * MPS_TO_MPH, 2)
        gust_mps = instant.get("wind_speed_of_gust")
        gust_mph = (
            round(float(gust_mps) * MPS_TO_MPH, 2)
            if gust_mps is not None
            else round(wind_mph * 1.35, 2)
        )
        temp_c = float(instant.get("air_temperature") or 5.0)

        next_1h = data.get("next_1_hours")
        next_6h = data.get("next_6_hours")
        precip_mm_hr = 0.0
        symbol = ""
        if next_1h:
            precip_mm_hr = float(
                ((next_1h.get("details") or {}).get("precipitation_amount")) or 0.0
            )
            symbol = str((next_1h.get("summary") or {}).get("symbol_code") or "")
        elif next_6h:
            precip_mm_hr = (
                float(((next_6h.get("details") or {}).get("precipitation_amount")) or 0.0) / 6.0
            )
            symbol = str((next_6h.get("summary") or {}).get("symbol_code") or "")

        liquid_in_hr = max(0.0, precip_mm_hr * MM_TO_INCH)
        sym_l = symbol.lower()
        if "sleet" in sym_l:
            rain_in_hr = round(liquid_in_hr * 0.5, 3)
            snow_in_hr = round(liquid_in_hr * 0.5 * 10.0, 3)
        elif "snow" in sym_l or (liquid_in_hr > 0 and temp_c <= 0.0):
            rain_in_hr = 0.0
            snow_in_hr = round(liquid_in_hr * 10.0, 3)
        else:
            rain_in_hr = round(liquid_in_hr, 3)
            snow_in_hr = 0.0

        parsed.append(
            (
                dt_utc,
                WeatherObservation(
                    wind_mph=wind_mph,
                    gust_mph=gust_mph,
                    rain_in_hr=rain_in_hr,
                    snow_in_hr=snow_in_hr,
                    forecast_hour=dt_utc.isoformat(),
                    extrapolated=False,
                    timezone=tz_name,
                ),
            )
        )
    return parsed


def _match_nearest(
    series: list[tuple[datetime, WeatherObservation]],
    target_utc: datetime,
    tz_name: str,
) -> WeatherObservation:
    last_dt, last_obs = series[-1]
    if target_utc > last_dt + timedelta(hours=3):
        return WeatherObservation(
            wind_mph=last_obs.wind_mph,
            gust_mph=last_obs.gust_mph,
            rain_in_hr=last_obs.rain_in_hr,
            snow_in_hr=last_obs.snow_in_hr,
            forecast_hour=last_obs.forecast_hour,
            extrapolated=True,
            timezone=tz_name,
        )
    best_obs = min(series, key=lambda item: abs((item[0] - target_utc).total_seconds()))[1]
    return WeatherObservation(
        wind_mph=best_obs.wind_mph,
        gust_mph=best_obs.gust_mph,
        rain_in_hr=best_obs.rain_in_hr,
        snow_in_hr=best_obs.snow_in_hr,
        forecast_hour=best_obs.forecast_hour,
        extrapolated=False,
        timezone=tz_name,
    )


class MetNoWeatherProvider:
    """MET Norway Locationforecast 2.0 client used as automatic real-weather fallback."""

    BASE_URL = "https://api.met.no/weatherapi/locationforecast/2.0/compact"

    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client

    def _fetch_point_series(
        self, lat_s: float, lng_s: float, client: httpx.Client
    ) -> list[tuple[datetime, WeatherObservation]]:
        cache_key = f"metno:v1:{lat_s:.2f}:{lng_s:.2f}"
        cached: list[tuple[datetime, WeatherObservation]] | None = cache.get(cache_key)
        if cached is not None:
            return cached

        params = {"lat": f"{lat_s:.2f}", "lon": f"{lng_s:.2f}"}
        payload = get_json_with_retry(
            client, self.BASE_URL, params=params, provider_name="MET Norway"
        )
        series = _parse_met_timeseries(payload, tz_name="UTC")
        cache.set(cache_key, series, timeout=CACHE_TTL_SECONDS)
        return series

    def _fetch_snapped_map(
        self,
        coords: Sequence[Coordinate],
        step_deg: float,
    ) -> dict[tuple[float, float], list[tuple[datetime, WeatherObservation]]]:
        unique_snapped = sorted({_snap_coord(c, step_deg) for c in coords})
        if self._client is not None:
            results = [
                self._fetch_point_series(lat_s, lng_s, self._client)
                for lat_s, lng_s in unique_snapped
            ]
            return dict(zip(unique_snapped, results, strict=True))

        with httpx.Client(
            headers={"User-Agent": USER_AGENT},
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=10),
        ) as client:
            if len(unique_snapped) <= 1:
                results = [
                    self._fetch_point_series(lat_s, lng_s, client)
                    for lat_s, lng_s in unique_snapped
                ]
            else:
                with ThreadPoolExecutor(max_workers=8) as pool:
                    results = list(
                        pool.map(
                            lambda pair: self._fetch_point_series(pair[0], pair[1], client),
                            unique_snapped,
                        )
                    )
        return dict(zip(unique_snapped, results, strict=True))

    def get_checkpoint_weather(
        self,
        points: Sequence[tuple[Coordinate, datetime]],
    ) -> list[WeatherObservation]:
        if not points:
            return []
        step_deg = 0.75
        series_map = self._fetch_snapped_map([c for c, _ in points], step_deg=step_deg)
        observations: list[WeatherObservation] = []
        for coord, eta_utc in points:
            eta = eta_utc.astimezone(UTC) if eta_utc.tzinfo else eta_utc.replace(tzinfo=UTC)
            tz_name = _approx_us_timezone(coord.lat, coord.lng)
            series = series_map[_snap_coord(coord, step_deg)]
            observations.append(_match_nearest(series, eta, tz_name))
        return observations

    def get_corridor_hourly_forecast(
        self,
        points: Sequence[Coordinate],
        start_hour_utc: datetime,
        hours: int = 49,
    ) -> list[list[WeatherObservation]]:
        if not points:
            return []
        step_deg = 0.75
        base_utc = start_hour_utc.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
        series_map = self._fetch_snapped_map(points, step_deg=step_deg)
        out: list[list[WeatherObservation]] = []
        for coord in points:
            series = series_map[_snap_coord(coord, step_deg)]
            out.append(
                [_match_nearest(series, base_utc + timedelta(hours=h), "UTC") for h in range(hours)]
            )
        return out


class FallbackWeatherProvider:
    """Tries Open-Meteo first; falls back to MET Norway automatically on HTTP 429 rate limits."""

    def __init__(self, primary: WeatherProvider, fallback: WeatherProvider) -> None:
        self.primary = primary
        self.fallback = fallback
        self.used_fallback = False

    def get_checkpoint_weather(
        self,
        points: Sequence[tuple[Coordinate, datetime]],
    ) -> list[WeatherObservation]:
        self.used_fallback = False
        try:
            return self.primary.get_checkpoint_weather(points)
        except UpstreamServiceError as exc:
            if "rate limit" not in str(exc).lower():
                raise
            self.used_fallback = True
            return self.fallback.get_checkpoint_weather(points)

    def get_corridor_hourly_forecast(
        self,
        points: Sequence[Coordinate],
        start_hour_utc: datetime,
        hours: int = 49,
    ) -> list[list[WeatherObservation]]:
        self.used_fallback = False
        try:
            return self.primary.get_corridor_hourly_forecast(points, start_hour_utc, hours)
        except UpstreamServiceError as exc:
            if "rate limit" not in str(exc).lower():
                raise
            self.used_fallback = True
            return self.fallback.get_corridor_hourly_forecast(points, start_hour_utc, hours)
