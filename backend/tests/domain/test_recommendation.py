"""Unit tests for route recommendation and lexicographic tie-breaking (§3.7)."""

from datetime import UTC, datetime

from apps.routing.domain.models import AnalyzedRoute, RouteSummary
from apps.routing.domain.recommendation import recommend_routes


def _route(
    route_id: str,
    label: str,
    *,
    no_travel: float = 0.0,
    severe: float = 0.0,
    high: float = 0.0,
    avg_risk: float = 0.5,
    duration_s: float = 36000.0,
) -> AnalyzedRoute:
    now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    summary = RouteSummary(
        miles_by_level={
            "low": max(0.0, 100.0 - no_travel - severe - high),
            "moderate": 0.0,
            "high": high,
            "severe": severe,
            "no_travel": no_travel,
        },
        avg_risk=avg_risk,
        max_risk=4 if no_travel > 0 else (3 if severe > 0 else (2 if high > 0 else 1)),
        max_risk_name="No Travel" if no_travel > 0 else "Moderate",
        checkpoint_counts={"low": 4, "moderate": 0, "high": 0, "severe": 0, "no_travel": 0},
        worst_checkpoint_index=0,
        worst_checkpoint_mile=0.0,
        worst_condition="Wind",
        has_no_travel=no_travel > 0,
        distance_mi=100.0,
        duration_s=duration_s,
        depart_utc=now,
        arrive_utc=now,
        depart_local="2026-12-10T06:00:00-06:00",
        arrive_local="2026-12-10T16:00:00-06:00",
    )
    return AnalyzedRoute(
        id=route_id,
        label=label,
        via="I-80",
        distance_mi=100.0,
        duration_s=duration_s,
        depart_utc=now,
        arrive_utc=now,
        depart_local="2026-12-10T06:00:00-06:00",
        arrive_local="2026-12-10T16:00:00-06:00",
        geometry_coords=[[-90.0, 40.0], [-89.0, 40.0]],
        risk_segments=[],
        summary=summary,
        checkpoints=[],
    )


def test_recommendation_demotes_no_travel_even_if_fastest() -> None:
    r_a = _route("a", "Route A", no_travel=15.0, duration_s=30000.0)
    r_b = _route("b", "Route B", severe=20.0, duration_s=36000.0)
    rec = recommend_routes([r_a, r_b])
    assert rec.recommended_route_id == "b"
    assert rec.status == "recommended"
    assert "No Travel" in rec.reason
    assert rec.ranking[0].separating_criterion == "no_travel_miles"


def test_recommendation_tie_breaks_severe_then_high_then_avg_risk_then_duration() -> None:
    # Tier 2: severe_miles
    r1 = _route("a", "Route A", severe=38.0, duration_s=30000.0)
    r2 = _route("b", "Route B", severe=0.0, high=50.0, duration_s=32520.0)
    rec = recommend_routes([r1, r2])
    assert rec.recommended_route_id == "b"
    assert "38" in rec.reason and "Severe" in rec.reason and "+42 min" in rec.reason

    # Tier 3: high_miles
    r3 = _route("c", "Route C", high=25.0, duration_s=30000.0)
    r4 = _route("d", "Route D", high=10.0, duration_s=31200.0)
    rec2 = recommend_routes([r3, r4])
    assert rec2.recommended_route_id == "d"
    assert rec2.ranking[0].separating_criterion == "high_miles"

    # Tier 4: avg_risk rounded to 2 decimals (0.501 vs 0.504 -> tie at 0.50 -> falls through to duration!)
    r5 = _route("e", "Route E", avg_risk=0.504, duration_s=30000.0)
    r6 = _route("f", "Route F", avg_risk=0.501, duration_s=33000.0)
    rec3 = recommend_routes([r5, r6])
    assert rec3.recommended_route_id == "e"
    assert rec3.ranking[0].separating_criterion == "duration"


def test_all_routes_no_travel_returns_no_safe_route_status() -> None:
    r_a = _route("a", "Route A", no_travel=40.0, duration_s=30000.0)
    r_b = _route("b", "Route B", no_travel=12.0, duration_s=34000.0)
    rec = recommend_routes([r_a, r_b])
    assert rec.recommended_route_id == "b"
    assert rec.status == "no_safe_route"
    assert rec.message is not None
    assert "later" in rec.message.lower() or "delay" in rec.message.lower()
