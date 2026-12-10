"""Provider tests for Open-Meteo using recorded API fixtures and respx."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
import respx
from apps.routing.domain.models import Coordinate
from apps.routing.providers.open_meteo import OpenMeteoWeatherProvider
from django.core.cache import cache

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


@respx.mock
def test_open_meteo_checkpoint_weather_caches_and_flags_extrapolation() -> None:
    cache.clear()
    payload = json.loads((FIXTURES / "open_meteo_multi.json").read_text(encoding="utf-8"))
    route = respx.get("https://api.open-meteo.com/v1/forecast").mock(
        return_value=httpx.Response(200, json=payload)
    )

    # First local time in Chicago fixture (utc_offset=-21600): convert to UTC
    first_local = datetime.fromisoformat(payload[0]["hourly"]["time"][0])
    first_utc = (first_local - timedelta(seconds=payload[0]["utc_offset_seconds"])).replace(
        tzinfo=UTC
    )
    last_local = datetime.fromisoformat(payload[1]["hourly"]["time"][-1])
    beyond_utc = (last_local - timedelta(seconds=payload[1]["utc_offset_seconds"])).replace(
        tzinfo=UTC
    ) + timedelta(hours=10)

    provider = OpenMeteoWeatherProvider()
    obs = provider.get_checkpoint_weather(
        [
            (Coordinate(41.881, -87.631), first_utc + timedelta(minutes=10)),
            (Coordinate(39.741, -104.991), beyond_utc),
        ]
    )
    assert route.call_count == 1
    assert len(obs) == 2
    assert obs[0].timezone == "America/Chicago"
    assert obs[0].extrapolated is False
    assert obs[1].timezone == "America/Denver"
    assert obs[1].extrapolated is True

    # Second identical rounded lookup should hit 30-minute cache with zero HTTP calls
    obs_cached = provider.get_checkpoint_weather(
        [(Coordinate(41.884, -87.634), first_utc + timedelta(minutes=12))]
    )
    assert route.call_count == 1
    assert obs_cached[0] == obs[0]


@respx.mock
def test_open_meteo_corridor_hourly_forecast_returns_49_steps() -> None:
    payload = json.loads((FIXTURES / "open_meteo_heatmap.json").read_text(encoding="utf-8"))
    respx.get("https://api.open-meteo.com/v1/forecast").mock(
        return_value=httpx.Response(200, json=payload)
    )
    base_utc = datetime.fromisoformat(payload[0]["hourly"]["time"][0]).replace(tzinfo=UTC)

    provider = OpenMeteoWeatherProvider()
    series = provider.get_corridor_hourly_forecast(
        [Coordinate(41.88, -87.63), Coordinate(39.74, -104.99)],
        start_hour_utc=base_utc,
        hours=49,
    )
    assert len(series) == 2
    assert len(series[0]) == 49
    assert len(series[1]) == 49
    assert pytest.approx(series[0][0].wind_mph) == round(
        float(payload[0]["hourly"]["wind_speed_10m"][0]), 2
    )
