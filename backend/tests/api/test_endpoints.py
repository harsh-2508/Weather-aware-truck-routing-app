"""End-to-end DRF API integration tests with recorded provider fixtures."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
import respx
from apps.routing.domain.risk import classify_checkpoint_risk
from apps.routing.models import AnalysisRecord
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.mark.django_db
@override_settings(MAPBOX_SECRET_TOKEN="sk.test-token", WEATHER_SCENARIO="")
@respx.mock
def test_geocode_endpoint_and_validation() -> None:
    payload = json.loads((FIXTURES / "mapbox_geocode_v6.json").read_text(encoding="utf-8"))
    respx.get("https://api.mapbox.com/search/geocode/v6/forward").mock(
        return_value=httpx.Response(200, json=payload)
    )

    client = APIClient()
    bad = client.get("/api/geocode?q=a")
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "invalid_query"

    ok = client.get("/api/geocode?q=Chicago")
    assert ok.status_code == 200
    assert ok.json()["suggestions"][0]["name"] == "Chicago"


@pytest.mark.django_db
@override_settings(MAPBOX_SECRET_TOKEN="sk.test-token", WEATHER_SCENARIO="")
@respx.mock
def test_analyze_and_lazy_heatmap_endpoints() -> None:
    cache.clear()
    primary = json.loads((FIXTURES / "mapbox_directions_primary.json").read_text(encoding="utf-8"))
    toll = json.loads((FIXTURES / "mapbox_directions_toll.json").read_text(encoding="utf-8"))
    om_multi = json.loads((FIXTURES / "open_meteo_multi.json").read_text(encoding="utf-8"))
    om_heatmap = json.loads((FIXTURES / "open_meteo_heatmap.json").read_text(encoding="utf-8"))

    def directions_handler(request: httpx.Request) -> httpx.Response:
        exclude = request.url.params.get("exclude")
        if exclude == "toll":
            return httpx.Response(200, json=toll)
        if exclude == "ferry":
            return httpx.Response(200, json={"code": "Ok", "routes": []})
        return httpx.Response(200, json=primary)

    respx.get(url__startswith="https://api.mapbox.com/directions/v5/mapbox/driving/").mock(
        side_effect=directions_handler
    )

    def weather_handler(request: httpx.Request) -> httpx.Response:
        lat_count = len(request.url.params.get("latitude", "").split(","))
        if "start_hour" in request.url.params:
            base = om_heatmap[0]
            return httpx.Response(200, json=[dict(base) for _ in range(lat_count)])
        base = om_multi[0]
        return httpx.Response(200, json=[dict(base) for _ in range(lat_count)])

    respx.get("https://api.open-meteo.com/v1/forecast").mock(side_effect=weather_handler)

    depart_iso = (datetime.now(UTC) + timedelta(hours=1)).replace(microsecond=0).isoformat()
    client = APIClient()
    resp = client.post(
        "/api/analyze",
        data={
            "origin": {"label": "Chicago, IL", "lat": 41.8781, "lng": -87.6298},
            "destination": {"label": "Rockford, IL", "lat": 41.5000, "lng": -89.5000},
            "departure": depart_iso,
            "load_weight_lb": 42000,
            "interval_mi": 25,
        },
        format="json",
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "analysis_id" in body
    assert len(body["routes"]) == 2
    assert body["routes"][0]["label"] == "Route A"
    assert len(body["routes"][0]["checkpoints"]) >= 2
    assert body["routes"][0]["risk_segments"]["type"] == "FeatureCollection"
    assert body["recommendation"]["recommended_route_id"] in {r["id"] for r in body["routes"]}
    assert any("Only 2 distinct route" in w for w in body["warnings"])

    analysis_id = body["analysis_id"]
    hm_resp = client.get(f"/api/analyses/{analysis_id}/heatmap")
    assert hm_resp.status_code == 200
    hm = hm_resp.json()
    assert hm["hours"] == 49
    assert 1 <= hm["point_count"] <= 400
    sample_pt = hm["points"][0]
    assert len(sample_pt["levels"]) == 49
    assert len(sample_pt["wind"]) == 49
    assert len(sample_pt["rain"]) == 49
    assert len(sample_pt["snow"]) == 49
    expected_risk = classify_checkpoint_risk(
        wind_mph=sample_pt["wind"][0],
        rain_in_hr=sample_pt["rain"][0],
        snow_in_hr=sample_pt["snow"][0],
        load_weight_lb=42000,
    )
    assert sample_pt["levels"][0] == int(expected_risk.level)


@pytest.mark.django_db
def test_analyze_validation_errors_and_expired_heatmap() -> None:
    client = APIClient()
    past_iso = (datetime.now(UTC) - timedelta(hours=3)).isoformat()
    resp = client.post(
        "/api/analyze",
        data={
            "origin": {"label": "A", "lat": 41.8, "lng": -87.6},
            "destination": {"label": "B", "lat": 41.8, "lng": -87.6},
            "departure": past_iso,
            "load_weight_lb": 120000,
            "interval_mi": 25,
        },
        format="json",
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"

    missing = client.get(f"/api/analyses/{uuid4()}/heatmap")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "analysis_not_found"

    expired = AnalysisRecord.objects.create(
        load_weight_lb=20000,
        departure_utc=timezone.now(),
        expires_at=timezone.now() - timedelta(minutes=5),
        response_json={},
        heatmap_context_json={},
    )
    exp_resp = client.get(f"/api/analyses/{expired.id}/heatmap")
    assert exp_resp.status_code == 404
    assert exp_resp.json()["error"]["code"] == "analysis_expired"


@pytest.mark.django_db
@override_settings(MAPBOX_SECRET_TOKEN="sk.test-token", WEATHER_SCENARIO="")
@respx.mock
def test_upstream_timeout_returns_504_without_traceback() -> None:
    respx.get(url__startswith="https://api.mapbox.com/directions/v5/mapbox/driving/").mock(
        side_effect=httpx.ReadTimeout("slow")
    )
    client = APIClient()
    depart_iso = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    resp = client.post(
        "/api/analyze",
        data={
            "origin": {"label": "Chicago", "lat": 41.8781, "lng": -87.6298},
            "destination": {"label": "Denver", "lat": 39.7392, "lng": -104.9903},
            "departure": depart_iso,
            "load_weight_lb": 35000,
            "interval_mi": 25,
        },
        format="json",
    )
    assert resp.status_code == 504
    assert resp.json()["error"]["code"] == "upstream_timeout"
    assert "Traceback" not in resp.content.decode("utf-8")


@pytest.mark.django_db
@override_settings(DEBUG=True, MAPBOX_SECRET_TOKEN="", WEATHER_SCENARIO="storm_corridor")
def test_demo_and_scenario_mode_end_to_end() -> None:
    client = APIClient()
    depart_iso = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    resp = client.post(
        "/api/analyze",
        data={
            "origin": {"label": "Chicago, IL", "lat": 41.8781, "lng": -87.6298},
            "destination": {"label": "Denver, CO", "lat": 39.7392, "lng": -104.9903},
            "departure": depart_iso,
            "load_weight_lb": 42000,
            "interval_mi": 25,
        },
        format="json",
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["scenario_active"] is True
    assert body["weather_scenario"] == "storm_corridor"
    assert len(body["routes"]) == 3
