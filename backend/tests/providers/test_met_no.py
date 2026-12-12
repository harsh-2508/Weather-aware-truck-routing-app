"""Tests for MET Norway fallback weather provider and automatic Open-Meteo 429 fallback."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from apps.routing.domain.models import Coordinate
from apps.routing.providers.base import UpstreamServiceError
from apps.routing.providers.met_no import FallbackWeatherProvider, MetNoWeatherProvider
from apps.routing.providers.open_meteo import OpenMeteoWeatherProvider
from django.core.cache import cache


@respx.mock
def test_met_no_parses_units_snow_and_fallback_on_open_meteo_429() -> None:
    cache.clear()
    now_hr = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)

    respx.get("https://api.open-meteo.com/v1/forecast").mock(
        return_value=httpx.Response(429, headers={"Retry-After": "10"})
    )
    met_payload = {
        "properties": {
            "timeseries": [
                {
                    "time": now_hr.strftime("%Y-%m-%dT%H:00:00Z"),
                    "data": {
                        "instant": {"details": {"air_temperature": -2.0, "wind_speed": 10.0}},
                        "next_1_hours": {
                            "summary": {"symbol_code": "heavysnow"},
                            "details": {"precipitation_amount": 2.54},
                        },
                    },
                },
                {
                    "time": (now_hr + timedelta(hours=1)).strftime("%Y-%m-%dT%H:00:00Z"),
                    "data": {
                        "instant": {"details": {"air_temperature": 12.0, "wind_speed": 5.0}},
                        "next_6_hours": {
                            "summary": {"symbol_code": "lightrain"},
                            "details": {"precipitation_amount": 15.24},
                        },
                    },
                },
            ]
        }
    }
    respx.get("https://api.met.no/weatherapi/locationforecast/2.0/compact").mock(
        return_value=httpx.Response(200, json=met_payload)
    )

    provider = FallbackWeatherProvider(
        primary=OpenMeteoWeatherProvider(),
        fallback=MetNoWeatherProvider(),
    )
    obs = provider.get_checkpoint_weather(
        [
            (Coordinate(41.88, -87.63), now_hr),
            (Coordinate(41.88, -87.63), now_hr + timedelta(hours=1)),
        ]
    )
    assert provider.used_fallback is True
    # 10 m/s -> ~22.37 mph, 2.54 mm liquid snow -> 0.1 in/hr * 10 = 1.0 in/hr snow
    assert obs[0].wind_mph == pytest.approx(22.37, abs=0.05)
    assert obs[0].snow_in_hr == pytest.approx(1.0, abs=0.01)
    assert obs[0].rain_in_hr == 0.0
    assert obs[0].timezone == "America/Chicago"

    # next_6_hours: 15.24 mm / 6 = 2.54 mm/hr -> 0.10 in/hr rain
    assert obs[1].rain_in_hr == pytest.approx(0.1, abs=0.01)
    assert obs[1].snow_in_hr == 0.0


def test_fallback_re_raises_non_rate_limit_errors() -> None:
    class FailingPrimary:
        def get_checkpoint_weather(self, points):
            raise UpstreamServiceError("Open-Meteo returned status 502.")

        def get_corridor_hourly_forecast(self, points, start_hour_utc, hours=49):
            raise UpstreamServiceError("Open-Meteo returned status 502.")

    fb = FallbackWeatherProvider(primary=FailingPrimary(), fallback=MetNoWeatherProvider())
    with pytest.raises(UpstreamServiceError, match="502"):
        fb.get_checkpoint_weather([(Coordinate(41.88, -87.63), datetime.now(UTC))])
