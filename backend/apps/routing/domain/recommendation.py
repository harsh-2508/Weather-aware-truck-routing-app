"""Lexicographic route recommendation and trade-off explanation (§3.7)."""

from __future__ import annotations

from collections.abc import Sequence

from apps.routing.domain.models import AnalyzedRoute, RankingEntry, Recommendation


def _sort_key(route: AnalyzedRoute) -> tuple[float, float, float, float, float, str]:
    miles = route.summary.miles_by_level
    return (
        round(miles.get("no_travel", 0.0), 6),
        round(miles.get("severe", 0.0), 6),
        round(miles.get("high", 0.0), 6),
        round(route.summary.avg_risk, 2),
        round(route.duration_s, 1),
        route.label,
    )


def _separating_criterion(better: AnalyzedRoute, worse: AnalyzedRoute) -> str:
    b = _sort_key(better)
    w = _sort_key(worse)
    names = ("no_travel_miles", "severe_miles", "high_miles", "avg_risk", "duration")
    for idx, name in enumerate(names):
        if b[idx] < w[idx]:
            return name
    return "tie"


def _build_reason(recommended: AnalyzedRoute, fastest: AnalyzedRoute) -> str:
    if recommended.id == fastest.id:
        if recommended.summary.has_no_travel:
            return (
                f"{recommended.label} is the fastest route and has the fewest "
                f"No Travel miles ({recommended.summary.miles_by_level['no_travel']:.0f} mi)."
            )
        return (
            f"{recommended.label} is both the fastest route and carries the lowest "
            f"overall weather risk (avg risk {recommended.summary.avg_risk:.2f})."
        )

    extra_min = max(0, round((recommended.duration_s - fastest.duration_s) / 60.0))
    time_phrase = f"for +{extra_min} min" if extra_min > 0 else "with similar travel time"

    rec_m = recommended.summary.miles_by_level
    fast_m = fastest.summary.miles_by_level

    for key, label in (
        ("no_travel", "No Travel"),
        ("severe", "Severe"),
        ("high", "High"),
    ):
        diff = fast_m.get(key, 0.0) - rec_m.get(key, 0.0)
        if diff > 0.5:
            if rec_m.get(key, 0.0) < 0.5:
                return (
                    f"{recommended.label} avoids {diff:.0f} mi of {label} weather "
                    f"that {fastest.label} (fastest) crosses, {time_phrase}."
                )
            return (
                f"{recommended.label} cuts {label} weather exposure by {diff:.0f} mi "
                f"compared to {fastest.label} (fastest), {time_phrase}."
            )

    return (
        f"{recommended.label} reduces mile-weighted average risk "
        f"({recommended.summary.avg_risk:.2f} vs {fastest.summary.avg_risk:.2f} on "
        f"{fastest.label} fastest), {time_phrase}."
    )


def recommend_routes(routes: Sequence[AnalyzedRoute]) -> Recommendation:
    """Rank analyzed routes lexicographically and explain the recommended choice."""
    if not routes:
        raise ValueError("At least one route is required for recommendation.")

    ordered = sorted(routes, key=_sort_key)
    recommended = ordered[0]
    fastest = min(routes, key=lambda r: r.duration_s)

    all_no_travel = all(r.summary.has_no_travel for r in ordered)
    status = "no_safe_route" if all_no_travel else "recommended"
    message = (
        "All available routes encounter No Travel weather conditions. "
        "Consider delaying departure until conditions improve."
        if all_no_travel
        else None
    )

    ranking: list[RankingEntry] = []
    for idx, route in enumerate(ordered):
        miles = route.summary.miles_by_level
        sep = _separating_criterion(route, ordered[idx + 1]) if idx + 1 < len(ordered) else None
        ranking.append(
            RankingEntry(
                route_id=route.id,
                label=route.label,
                rank=idx + 1,
                no_travel_miles=round(miles.get("no_travel", 0.0), 2),
                severe_miles=round(miles.get("severe", 0.0), 2),
                high_miles=round(miles.get("high", 0.0), 2),
                avg_risk_rounded=round(route.summary.avg_risk, 2),
                duration_s=round(route.duration_s, 1),
                separating_criterion=sep,
            )
        )

    return Recommendation(
        recommended_route_id=recommended.id,
        recommended_label=recommended.label,
        status=status,
        reason=_build_reason(recommended, fastest),
        message=message,
        ranking=ranking,
    )
