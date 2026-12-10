"""Cumulative annotation tracking, N-mile checkpoint sampling, and ETA calculation (§3.3)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from apps.routing.domain.geo import METERS_PER_MILE, interpolate_coord
from apps.routing.domain.models import Checkpoint, Coordinate


def compute_cumulative_annotations(
    coords_count: int,
    segment_distances_m: Sequence[float],
    segment_durations_s: Sequence[float],
) -> tuple[list[float], list[float]]:
    """Build cumulative miles and cumulative seconds aligned 1-to-1 with geometry vertices."""
    if coords_count < 2:
        raise ValueError("Route geometry must contain at least 2 coordinates.")
    expected = coords_count - 1
    if len(segment_distances_m) != expected or len(segment_durations_s) != expected:
        raise ValueError(
            f"Per-segment annotation lengths ({len(segment_distances_m)}, "
            f"{len(segment_durations_s)}) must equal coords - 1 ({expected})."
        )

    cum_dist_mi = [0.0]
    cum_dur_s = [0.0]
    total_m = 0.0
    total_s = 0.0
    for dist_m, dur_s in zip(segment_distances_m, segment_durations_s, strict=True):
        total_m += max(0.0, dist_m)
        total_s += max(0.0, dur_s)
        cum_dist_mi.append(total_m / METERS_PER_MILE)
        cum_dur_s.append(total_s)
    return cum_dist_mi, cum_dur_s


def build_checkpoints(
    coords: Sequence[Coordinate],
    segment_distances_m: Sequence[float],
    segment_durations_s: Sequence[float],
    departure_utc: datetime,
    interval_mi: int,
) -> tuple[list[Checkpoint], list[float]]:
    """Sample mile 0, every N miles along the geometry, and destination as the final checkpoint."""
    if interval_mi not in (10, 25, 50):
        raise ValueError("interval_mi must be one of 10, 25, or 50.")

    dep_utc = (
        departure_utc.astimezone(UTC)
        if departure_utc.tzinfo is not None
        else departure_utc.replace(tzinfo=UTC)
    )
    cum_dist_mi, cum_dur_s = compute_cumulative_annotations(
        len(coords), segment_distances_m, segment_durations_s
    )
    total_mi = cum_dist_mi[-1]

    target_miles: list[float] = [0.0]
    next_mi = float(interval_mi)
    while next_mi < total_mi - 1e-6:
        target_miles.append(next_mi)
        next_mi += float(interval_mi)
    if total_mi > 1e-6:
        target_miles.append(total_mi)

    checkpoints: list[Checkpoint] = []
    seg_idx = 0
    last_seg = len(coords) - 2

    for idx, target_mi in enumerate(target_miles):
        while seg_idx < last_seg and cum_dist_mi[seg_idx + 1] < target_mi - 1e-9:
            seg_idx += 1

        seg_start_mi = cum_dist_mi[seg_idx]
        seg_end_mi = cum_dist_mi[seg_idx + 1]
        seg_len_mi = seg_end_mi - seg_start_mi
        if seg_len_mi > 1e-12:
            fraction = max(0.0, min(1.0, (target_mi - seg_start_mi) / seg_len_mi))
        else:
            fraction = 0.0

        pos = interpolate_coord(coords[seg_idx], coords[seg_idx + 1], fraction)
        dur_s = cum_dur_s[seg_idx] + fraction * (cum_dur_s[seg_idx + 1] - cum_dur_s[seg_idx])
        eta_utc = dep_utc + timedelta(seconds=dur_s)

        checkpoints.append(
            Checkpoint(
                index=idx,
                mile=round(target_mi, 4),
                lat=pos.lat,
                lng=pos.lng,
                eta_utc=eta_utc,
                eta_local=eta_utc.isoformat(),
                timezone="UTC",
            )
        )

    return checkpoints, cum_dist_mi
