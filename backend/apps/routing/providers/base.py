"""Provider interfaces and shared upstream error types."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from apps.routing.domain.models import (
    Coordinate,
    GeocodedPlace,
    RawRoute,
    WeatherObservation,
)


class UpstreamServiceError(Exception):
    """Raised when an upstream provider fails or returns invalid data (HTTP 502)."""


class UpstreamTimeoutError(Exception):
    """Raised when an upstream provider times out after retries (HTTP 504)."""


class GeocodingProvider(Protocol):
    """Resolves text queries into coordinate suggestions."""

    def autocomplete(self, query: str, limit: int = 5) -> list[GeocodedPlace]: ...


class RoutingProvider(Protocol):
    """Fetches up to 3 distinct driving routes with per-segment annotations."""

    def get_routes(
        self,
        origin: Coordinate,
        destination: Coordinate,
    ) -> tuple[list[RawRoute], list[str]]: ...


class WeatherProvider(Protocol):
    """Fetches forecast weather observations for checkpoints and corridor grids."""

    def get_checkpoint_weather(
        self,
        points: Sequence[tuple[Coordinate, datetime]],
    ) -> list[WeatherObservation]: ...

    def get_corridor_hourly_forecast(
        self,
        points: Sequence[Coordinate],
        start_hour_utc: datetime,
        hours: int = 49,
    ) -> list[list[WeatherObservation]]: ...
