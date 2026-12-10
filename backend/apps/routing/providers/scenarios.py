"""Deterministic synthetic weather scenarios for demos and testing (§7)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from apps.routing.domain.models import Coordinate, WeatherObservation

SUPPORTED_SCENARIOS = frozenset({"storm_corridor", "blizzard_pass", "crosswind_warning"})


def _synthetic_observation(
    coord: Coordinate,
    target_utc: datetime,
    scenario: str,
    tz_name: str = "UTC",
) -> WeatherObservation:
    """Compute deterministic weather at (lat, lng, hour) for a named scenario."""
    # Storm center moves slowly eastward over time
    hour_mod = (target_utc.hour + target_utc.day * 24) % 48
    lng_shift = (hour_mod - 12) * 0.12

    if scenario == "storm_corridor":
        # Severe storm band around lat ~41.5 (e.g. I-80 northern corridor), calm south of lat 40.3
        dist = math.hypot((coord.lat - 41.4) * 1.4, (coord.lng - (-96.5 + lng_shift)) * 0.45)
        intensity = max(0.0, 1.0 - dist / 2.2)
        wind = 14.0 + intensity * 44.0  # up to 58 mph at core
        rain = max(0.0, intensity * 0.85)
        snow = 0.0
    elif scenario == "blizzard_pass":
        # Broad severe blizzard across all mid-corridor latitudes
        dist = math.hypot((coord.lat - 40.8) * 0.7, (coord.lng - (-96.0 + lng_shift)) * 0.35)
        intensity = max(0.0, 1.0 - dist / 3.2)
        wind = 20.0 + intensity * 38.0
        rain = 0.0
        snow = max(0.0, intensity * 3.4)
    elif scenario == "crosswind_warning":
        # 38-48 mph crosswind zone in western plains to showcase 30k / 40k load escalation
        dist = math.hypot((coord.lat - 41.2) * 1.2, (coord.lng - (-100.5 + lng_shift)) * 0.4)
        intensity = max(0.0, 1.0 - dist / 2.5)
        wind = 16.0 + intensity * 33.0  # peaks ~49 mph
        rain = max(0.0, intensity * 0.18)
        snow = 0.0
    else:
        wind, rain, snow = 12.0, 0.0, 0.0

    rounded_hr = (target_utc + timedelta(minutes=30)).replace(minute=0, second=0, microsecond=0)
    return WeatherObservation(
        wind_mph=round(wind, 2),
        gust_mph=round(wind + 8.0, 2),
        rain_in_hr=round(rain, 3),
        snow_in_hr=round(snow, 3),
        forecast_hour=rounded_hr.isoformat(),
        extrapolated=False,
        timezone=tz_name,
    )


class ScenarioWeatherProvider:
    """Injects deterministic synthetic weather when WEATHER_SCENARIO is enabled."""

    def __init__(self, scenario_name: str) -> None:
        if scenario_name not in SUPPORTED_SCENARIOS:
            raise ValueError(
                f"Unknown WEATHER_SCENARIO={scenario_name!r}. "
                f"Supported: {', '.join(sorted(SUPPORTED_SCENARIOS))}."
            )
        self.scenario_name = scenario_name

    def get_checkpoint_weather(
        self,
        points: Sequence[tuple[Coordinate, datetime]],
    ) -> list[WeatherObservation]:
        return [
            _synthetic_observation(
                coord,
                eta.astimezone(UTC) if eta.tzinfo else eta.replace(tzinfo=UTC),
                self.scenario_name,
                tz_name="America/Chicago" if coord.lng > -101.0 else "America/Denver",
            )
            for coord, eta in points
        ]

    def get_corridor_hourly_forecast(
        self,
        points: Sequence[Coordinate],
        start_hour_utc: datetime,
        hours: int = 49,
    ) -> list[list[WeatherObservation]]:
        base = start_hour_utc.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
        return [
            [
                _synthetic_observation(pt, base + timedelta(hours=h), self.scenario_name)
                for h in range(hours)
            ]
            for pt in points
        ]
