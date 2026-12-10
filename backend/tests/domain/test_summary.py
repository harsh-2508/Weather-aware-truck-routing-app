"""Unit tests for midpoint mile attribution, route summary, and risk segments (§3.6)."""

from datetime import UTC, datetime, timedelta

import pytest
from apps.routing.domain.models import Checkpoint, Coordinate, RiskLevel, WeatherObservation
from apps.routing.domain.risk import classify_checkpoint_risk
from apps.routing.domain.summary import build_risk_segments, compute_route_summary


def _make_cp(index: int, mile: float, wind_mph: float, load_lb: int = 20_000) -> Checkpoint:
    depart = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    return Checkpoint(
        index=index,
        mile=mile,
        lat=40.0,
        lng=-90.0 + index * 0.1,
        eta_utc=depart + timedelta(minutes=index * 30),
        eta_local="2026-12-10T06:00:00-06:00",
        timezone="America/Chicago",
        weather=WeatherObservation(
            wind_mph=wind_mph,
            gust_mph=wind_mph + 5.0,
            rain_in_hr=0.0,
            snow_in_hr=0.0,
            forecast_hour="2026-12-10T12:00:00Z",
            extrapolated=False,
            timezone="America/Chicago",
        ),
        risk=classify_checkpoint_risk(wind_mph, 0.0, 0.0, load_lb),
    )


def test_mile_attribution_sums_to_total_distance_and_summary_math() -> None:
    # Checkpoints at 0, 25, 50, 65 (total 65 mi)
    # Ownership:
    # cp0 (LOW, wind=10):      [0, 12.5]   -> 12.5 mi
    # cp1 (HIGH, wind=38):     [12.5, 37.5] -> 25.0 mi
    # cp2 (SEVERE, wind=48):   [37.5, 57.5] -> 20.0 mi
    # cp3 (MODERATE, wind=28): [57.5, 65.0] -> 7.5 mi
    cps = [
        _make_cp(0, 0.0, 10.0),
        _make_cp(1, 25.0, 38.0),
        _make_cp(2, 50.0, 48.0),
        _make_cp(3, 65.0, 28.0),
    ]
    summary = compute_route_summary(
        checkpoints=cps,
        total_distance_mi=65.0,
        duration_s=5700.0,
        depart_utc=cps[0].eta_utc,
        arrive_utc=cps[-1].eta_utc,
        depart_local=cps[0].eta_local,
        arrive_local=cps[-1].eta_local,
    )

    assert sum(summary.miles_by_level.values()) == pytest.approx(65.0, abs=1e-6)
    assert summary.miles_by_level["low"] == pytest.approx(12.5, abs=1e-6)
    assert summary.miles_by_level["high"] == pytest.approx(25.0, abs=1e-6)
    assert summary.miles_by_level["severe"] == pytest.approx(20.0, abs=1e-6)
    assert summary.miles_by_level["moderate"] == pytest.approx(7.5, abs=1e-6)
    assert summary.miles_by_level["no_travel"] == pytest.approx(0.0, abs=1e-6)

    expected_avg = (12.5 * 0 + 25.0 * 2 + 20.0 * 3 + 7.5 * 1) / 65.0
    assert summary.avg_risk == pytest.approx(expected_avg, abs=1e-4)
    assert summary.max_risk == RiskLevel.SEVERE
    assert summary.worst_checkpoint_index == 2
    assert summary.has_no_travel is False


def test_build_risk_segments_covers_full_route() -> None:
    coords = [Coordinate(40.0, -90.0), Coordinate(40.0, -89.5), Coordinate(40.0, -89.0)]
    cum_dist = [0.0, 30.0, 60.0]
    cps = [_make_cp(0, 0.0, 10.0), _make_cp(1, 30.0, 48.0), _make_cp(2, 60.0, 10.0)]
    segments = build_risk_segments(coords, cum_dist, cps, total_distance_mi=60.0)
    assert len(segments) == 3
    assert [s.level for s in segments] == [RiskLevel.LOW, RiskLevel.SEVERE, RiskLevel.LOW]
    assert segments[0].coordinates[0] == [-90.0, 40.0]
    assert segments[-1].coordinates[-1] == [-89.0, 40.0]
