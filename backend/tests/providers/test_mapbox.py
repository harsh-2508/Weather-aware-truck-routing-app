"""Provider tests for Mapbox Geocoding v6 and Directions v5 using respx fixtures."""

import json
from pathlib import Path

import httpx
import pytest
import respx
from apps.routing.domain.models import Coordinate
from apps.routing.providers.base import UpstreamTimeoutError
from apps.routing.providers.mapbox import MapboxGeocodingProvider, MapboxRoutingProvider

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


@respx.mock
def test_mapbox_geocoding_parses_v6_response() -> None:
    payload = json.loads((FIXTURES / "mapbox_geocode_v6.json").read_text(encoding="utf-8"))
    route = respx.get("https://api.mapbox.com/search/geocode/v6/forward").mock(
        return_value=httpx.Response(200, json=payload)
    )
    provider = MapboxGeocodingProvider("sk.test")
    results = provider.autocomplete("Chicago")
    assert route.called
    assert len(results) == 1
    assert results[0].name == "Chicago"
    assert results[0].lat == pytest.approx(41.8781)
    assert results[0].lng == pytest.approx(-87.6298)


@respx.mock
def test_mapbox_directions_dedupes_and_uses_diversity_fallback() -> None:
    primary = json.loads((FIXTURES / "mapbox_directions_primary.json").read_text(encoding="utf-8"))
    toll = json.loads((FIXTURES / "mapbox_directions_toll.json").read_text(encoding="utf-8"))
    ferry = {"code": "Ok", "routes": []}

    def handler(request: httpx.Request) -> httpx.Response:
        exclude = request.url.params.get("exclude")
        if exclude == "toll":
            return httpx.Response(200, json=toll)
        if exclude == "ferry":
            return httpx.Response(200, json=ferry)
        return httpx.Response(200, json=primary)

    respx.get(url__startswith="https://api.mapbox.com/directions/v5/mapbox/driving/").mock(
        side_effect=handler
    )

    provider = MapboxRoutingProvider("sk.test")
    routes, warnings = provider.get_routes(
        Coordinate(41.8781, -87.6298), Coordinate(41.5000, -89.5000)
    )

    # Primary had 2 routes that are duplicates (~22m apart), plus 1 distinct from exclude=toll -> 2 total
    assert len(routes) == 2
    assert routes[0].via == "I-80 W"
    assert routes[1].via == "I-55 S, US-24 W"
    assert any("Only 2 distinct route" in w for w in warnings)


@respx.mock
def test_mapbox_timeout_retries_and_raises_504_error() -> None:
    respx.get("https://api.mapbox.com/search/geocode/v6/forward").mock(
        side_effect=httpx.ReadTimeout("timed out")
    )
    provider = MapboxGeocodingProvider("sk.test")
    with pytest.raises(UpstreamTimeoutError):
        provider.autocomplete("Chicago")
