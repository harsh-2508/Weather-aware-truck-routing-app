"""Midpoint mile attribution, route summary math, and GeoJSON risk_segments (§3.6)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from apps.routing.domain.geo import interpolate_coord, simplify_polyline
from apps.routing.domain.models import (
    Checkpoint,
    Coordinate,
    RiskFeatureSegment,
    RiskLevel,
    RouteSummary,
)


def checkpoint_ownership_ranges(
    checkpoints: Sequence[Checkpoint],
    total_distance_mi: float,
) -> list[tuple[float, float]]:
    """Compute [start_mi, end_mi] stretch owned by each checkpoint (sums exactly to total_distance_mi)."""
    n = len(checkpoints)
    if n == 0:
        return []
    if n == 1:
        return [(0.0, total_distance_mi)]

    ranges: list[tuple[float, float]] = []
    for i in range(n):
        start_mi = 0.0 if i == 0 else (checkpoints[i - 1].mile + checkpoints[i].mile) / 2.0
        end_mi = (
            total_distance_mi
            if i == n - 1
            else (checkpoints[i].mile + checkpoints[i + 1].mile) / 2.0
        )
        ranges.append((start_mi, end_mi))
    return ranges


def compute_route_summary(
    checkpoints: Sequence[Checkpoint],
    total_distance_mi: float,
    duration_s: float,
    depart_utc: datetime,
    arrive_utc: datetime,
    depart_local: str,
    arrive_local: str,
) -> RouteSummary:
    """Aggregate mile-weighted risk metrics across a scored route's checkpoints."""
    miles_by_level = {lvl.key: 0.0 for lvl in RiskLevel}
    checkpoint_counts = {lvl.key: 0 for lvl in RiskLevel}

    ranges = checkpoint_ownership_ranges(checkpoints, total_distance_mi)
    weighted_risk_sum = 0.0
    worst_cp = checkpoints[0]
    worst_score = (-1, -1.0)

    for cp, (start_mi, end_mi) in zip(checkpoints, ranges, strict=True):
        if cp.risk is None:
            raise ValueError(f"Checkpoint {cp.index} is missing risk classification.")
        owned_mi = max(0.0, end_mi - start_mi)
        level = cp.risk.level
        miles_by_level[level.key] += owned_mi
        checkpoint_counts[level.key] += 1
        weighted_risk_sum += owned_mi * float(int(level))

        weather_severity = (
            (cp.weather.wind_mph / 55.0)
            + (cp.weather.rain_in_hr / 1.0)
            + (cp.weather.snow_in_hr / 3.0)
            if cp.weather is not None
            else 0.0
        )
        score = (int(level), weather_severity)
        if score > worst_score:
            worst_score = score
            worst_cp = cp

    avg_risk = weighted_risk_sum / total_distance_mi if total_distance_mi > 0 else 0.0
    max_risk_level = worst_cp.risk.level if worst_cp.risk is not None else RiskLevel.LOW
    worst_condition = worst_cp.risk.driving_condition if worst_cp.risk is not None else "Clear"

    return RouteSummary(
        miles_by_level={k: round(v, 3) for k, v in miles_by_level.items()},
        avg_risk=round(avg_risk, 4),
        max_risk=int(max_risk_level),
        max_risk_name=max_risk_level.label,
        checkpoint_counts=checkpoint_counts,
        worst_checkpoint_index=worst_cp.index,
        worst_checkpoint_mile=round(worst_cp.mile, 2),
        worst_condition=worst_condition,
        has_no_travel=miles_by_level[RiskLevel.NO_TRAVEL.key] > 0.0,
        distance_mi=round(total_distance_mi, 2),
        duration_s=round(duration_s, 1),
        depart_utc=depart_utc,
        arrive_utc=arrive_utc,
        depart_local=depart_local,
        arrive_local=arrive_local,
    )


def _coord_at_mile(
    coords: Sequence[Coordinate],
    cum_dist_mi: Sequence[float],
    target_mi: float,
    start_seg: int = 0,
) -> tuple[Coordinate, int]:
    last_seg = len(coords) - 2
    seg = start_seg
    while seg < last_seg and cum_dist_mi[seg + 1] < target_mi - 1e-9:
        seg += 1
    seg_len = cum_dist_mi[seg + 1] - cum_dist_mi[seg]
    fraction = (target_mi - cum_dist_mi[seg]) / seg_len if seg_len > 1e-12 else 0.0
    return interpolate_coord(coords[seg], coords[seg + 1], fraction), seg


def build_risk_segments(
    coords: Sequence[Coordinate],
    cum_dist_mi: Sequence[float],
    checkpoints: Sequence[Checkpoint],
    total_distance_mi: float,
    max_total_points: int = 3000,
) -> list[RiskFeatureSegment]:
    """Slice route geometry along checkpoint ownership boundaries and merge same-level runs."""
    if len(coords) < 2 or not checkpoints:
        return []

    ranges = checkpoint_ownership_ranges(checkpoints, total_distance_mi)
    # Merge adjacent stretches sharing the same risk level
    merged_stretches: list[tuple[float, float, RiskLevel]] = []
    for cp, (start_mi, end_mi) in zip(checkpoints, ranges, strict=True):
        if cp.risk is None:
            raise ValueError(f"Checkpoint {cp.index} is missing risk classification.")
        lvl = cp.risk.level
        if merged_stretches and merged_stretches[-1][2] == lvl:
            prev_start, _, _ = merged_stretches[-1]
            merged_stretches[-1] = (prev_start, end_mi, lvl)
        else:
            merged_stretches.append((start_mi, end_mi, lvl))

    raw_segments: list[tuple[list[Coordinate], RiskLevel]] = []
    seg_cursor = 0
    total_raw_points = 0
    for start_mi, end_mi, lvl in merged_stretches:
        if end_mi <= start_mi + 1e-9:
            continue
        start_pt, seg_cursor = _coord_at_mile(coords, cum_dist_mi, start_mi, seg_cursor)
        pts: list[Coordinate] = [start_pt]

        v_idx = seg_cursor + 1
        while v_idx < len(coords) and cum_dist_mi[v_idx] < end_mi - 1e-9:
            if cum_dist_mi[v_idx] > start_mi + 1e-9:
                pts.append(coords[v_idx])
            v_idx += 1

        end_pt, seg_cursor = _coord_at_mile(coords, cum_dist_mi, end_mi, seg_cursor)
        if pts[-1] != end_pt:
            pts.append(end_pt)
        if len(pts) >= 2:
            raw_segments.append((pts, lvl))
            total_raw_points += len(pts)

    per_seg_budget_scale = (
        max_total_points / total_raw_points if total_raw_points > max_total_points else 1.0
    )

    features: list[RiskFeatureSegment] = []
    for pts, lvl in raw_segments:
        if per_seg_budget_scale < 1.0 and len(pts) > 4:
            budget = max(4, int(len(pts) * per_seg_budget_scale))
            pts = simplify_polyline(pts, max_points=budget)
        features.append(
            RiskFeatureSegment(
                coordinates=[[round(p.lng, 6), round(p.lat, 6)] for p in pts],
                level=int(lvl),
                level_name=lvl.label,
            )
        )
    return features
