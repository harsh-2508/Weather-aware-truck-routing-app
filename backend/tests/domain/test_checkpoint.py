"""Unit tests for cumulative annotations, checkpoint spacing, and ETA interpolation (§3.3)."""

from datetime import UTC, datetime, timedelta

import pytest
from apps.routing.domain.checkpoint import build_checkpoints
from apps.routing.domain.models import Coordinate


def test_build_checkpoints_non_uniform_speeds_and_destination_included() -> None:
    # 3 segments:
    # Seg 0: 30 miles in 1800s (60 mph) -> cum dist 30 mi, cum dur 1800s
    # Seg 1: 30 miles in 3600s (30 mph) -> cum dist 60 mi, cum dur 5400s
    # Seg 2: 5 miles in 300s (60 mph)   -> cum dist 65 mi, cum dur 5700s
    meters_per_mile = 1609.344
    coords = [
        Coordinate(lat=40.0, lng=-90.0),
        Coordinate(lat=40.0, lng=-89.5),
        Coordinate(lat=40.0, lng=-89.0),
        Coordinate(lat=40.0, lng=-88.9),
    ]
    seg_dist_m = [30 * meters_per_mile, 30 * meters_per_mile, 5 * meters_per_mile]
    seg_dur_s = [1800.0, 3600.0, 300.0]
    depart = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)

    checkpoints, cum_dist_mi = build_checkpoints(
        coords=coords,
        segment_distances_m=seg_dist_m,
        segment_durations_s=seg_dur_s,
        departure_utc=depart,
        interval_mi=25,
    )

    assert pytest.approx(cum_dist_mi[-1], abs=1e-6) == 65.0
    assert [pytest.approx(cp.mile, abs=1e-6) for cp in checkpoints] == [0.0, 25.0, 50.0, 65.0]

    # Mile 0 -> depart + 0s
    assert checkpoints[0].eta_utc == depart
    # Mile 25 -> 25/30 of Seg 0 = 1500s
    assert checkpoints[1].eta_utc == depart + timedelta(seconds=1500)
    assert checkpoints[1].lng == pytest.approx(-90.0 + (25.0 / 30.0) * 0.5, abs=1e-6)
    # Mile 50 -> 1800s (Seg 0) + (20/30)*3600s (Seg 1) = 4200s (NOT avg speed!)
    assert checkpoints[2].eta_utc == depart + timedelta(seconds=4200)
    # Mile 65 (destination) -> 5700s
    assert checkpoints[3].eta_utc == depart + timedelta(seconds=5700)
    assert checkpoints[3].lng == pytest.approx(-88.9, abs=1e-6)


def test_build_checkpoints_exact_multiple_does_not_duplicate_destination() -> None:
    meters_per_mile = 1609.344
    coords = [Coordinate(lat=40.0, lng=-90.0), Coordinate(lat=40.0, lng=-89.0)]
    checkpoints, _ = build_checkpoints(
        coords=coords,
        segment_distances_m=[50.0 * meters_per_mile],
        segment_durations_s=[3600.0],
        departure_utc=datetime(2026, 12, 10, 12, 0, tzinfo=UTC),
        interval_mi=25,
    )
    assert [pytest.approx(cp.mile, abs=1e-6) for cp in checkpoints] == [0.0, 25.0, 50.0]


def test_build_checkpoints_rejects_mismatched_annotations() -> None:
    with pytest.raises(ValueError, match="annotation"):
        build_checkpoints(
            coords=[Coordinate(40.0, -90.0), Coordinate(40.0, -89.0)],
            segment_distances_m=[1000.0, 1000.0],
            segment_durations_s=[60.0],
            departure_utc=datetime(2026, 12, 10, 12, 0, tzinfo=UTC),
            interval_mi=25,
        )
