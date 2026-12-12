"""Provider factory wiring settings to concrete adapters."""

from __future__ import annotations

from django.conf import settings

from apps.routing.api.exceptions import ApiError
from apps.routing.providers.base import GeocodingProvider, RoutingProvider, WeatherProvider
from apps.routing.providers.demo_fallback import DemoGeocodingProvider, DemoRoutingProvider
from apps.routing.providers.mapbox import MapboxGeocodingProvider, MapboxRoutingProvider
from apps.routing.providers.met_no import FallbackWeatherProvider, MetNoWeatherProvider
from apps.routing.providers.open_meteo import OpenMeteoWeatherProvider
from apps.routing.providers.scenarios import ScenarioWeatherProvider


def get_geocoding_provider() -> GeocodingProvider:
    token = getattr(settings, "MAPBOX_SECRET_TOKEN", "").strip()
    if token:
        return MapboxGeocodingProvider(access_token=token)
    if settings.DEBUG:
        return DemoGeocodingProvider()
    raise ApiError(
        code="configuration_error",
        message="MAPBOX_SECRET_TOKEN is not configured on the server.",
        http_status=502,
    )


def get_routing_provider() -> RoutingProvider:
    token = getattr(settings, "MAPBOX_SECRET_TOKEN", "").strip()
    if token:
        return MapboxRoutingProvider(access_token=token)
    if settings.DEBUG:
        return DemoRoutingProvider()
    raise ApiError(
        code="configuration_error",
        message="MAPBOX_SECRET_TOKEN is not configured on the server.",
        http_status=502,
    )


def get_weather_provider() -> tuple[WeatherProvider, str | None]:
    scenario = getattr(settings, "WEATHER_SCENARIO", "").strip()
    if scenario:
        return ScenarioWeatherProvider(scenario), scenario
    horizon_days = int(getattr(settings, "FORECAST_HORIZON_DAYS", 7))
    api_key = getattr(settings, "OPEN_METEO_API_KEY", "").strip()
    primary = OpenMeteoWeatherProvider(forecast_days=max(10, horizon_days + 3), api_key=api_key)
    return FallbackWeatherProvider(primary=primary, fallback=MetNoWeatherProvider()), None
