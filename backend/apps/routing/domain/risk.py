"""Single-source-of-truth risk classification and load escalation rules (§3.5)."""

from __future__ import annotations

from dataclasses import dataclass

from apps.routing.domain.models import RiskLevel, RiskResult


@dataclass(frozen=True, slots=True)
class ThresholdRule:
    """Single threshold step evaluated from highest severity downward."""

    level: RiskLevel
    lower_bound: float
    inclusive: bool

    def matches(self, value: float) -> bool:
        return value >= self.lower_bound if self.inclusive else value > self.lower_bound


@dataclass(frozen=True, slots=True)
class LoadWindRule:
    """Wind + load-weight escalation rule."""

    min_wind_mph: float
    max_wind_exclusive_mph: float | None
    min_load_strict_lb: int
    target_level: RiskLevel


# Single source of truth for §3.5 condition thresholds.
CONDITION_THRESHOLDS: dict[str, tuple[ThresholdRule, ...]] = {
    "wind": (
        ThresholdRule(RiskLevel.NO_TRAVEL, 55.0, inclusive=True),
        ThresholdRule(RiskLevel.SEVERE, 45.0, inclusive=True),
        ThresholdRule(RiskLevel.HIGH, 35.0, inclusive=True),
        ThresholdRule(RiskLevel.MODERATE, 25.0, inclusive=True),
    ),
    "rain": (
        ThresholdRule(RiskLevel.NO_TRAVEL, 1.00, inclusive=False),  # strict >1.00
        ThresholdRule(RiskLevel.SEVERE, 0.50, inclusive=True),
        ThresholdRule(RiskLevel.HIGH, 0.25, inclusive=True),
        ThresholdRule(RiskLevel.MODERATE, 0.10, inclusive=True),
    ),
    "snow": (
        ThresholdRule(RiskLevel.NO_TRAVEL, 3.00, inclusive=False),  # strict >3.0
        ThresholdRule(RiskLevel.SEVERE, 2.00, inclusive=True),
        ThresholdRule(RiskLevel.HIGH, 1.00, inclusive=True),
        ThresholdRule(RiskLevel.MODERATE, 0.50, inclusive=True),
    ),
}

LOAD_WIND_RULES: tuple[LoadWindRule, ...] = (
    LoadWindRule(
        min_wind_mph=45.0,
        max_wind_exclusive_mph=55.0,
        min_load_strict_lb=30_000,
        target_level=RiskLevel.NO_TRAVEL,
    ),
    LoadWindRule(
        min_wind_mph=35.0,
        max_wind_exclusive_mph=45.0,
        min_load_strict_lb=40_000,
        target_level=RiskLevel.SEVERE,
    ),
)


def classify_condition(condition: str, value: float) -> RiskLevel:
    """Classify a single weather metric using CONDITION_THRESHOLDS."""
    for rule in CONDITION_THRESHOLDS[condition]:
        if rule.matches(value):
            return rule.level
    return RiskLevel.LOW


def classify_checkpoint_risk(
    wind_mph: float,
    rain_in_hr: float,
    snow_in_hr: float,
    load_weight_lb: int,
) -> RiskResult:
    """Compute base weather risk, apply load-weight escalations, and build reasons."""
    wind_level = classify_condition("wind", wind_mph)
    rain_level = classify_condition("rain", rain_in_hr)
    snow_level = classify_condition("snow", snow_in_hr)

    base_level = max(wind_level, rain_level, snow_level)
    final_level = base_level
    reasons: list[str] = []
    load_adjusted = False

    if wind_level >= RiskLevel.MODERATE:
        reasons.append(f"Wind {wind_mph:.0f} mph ({wind_level.label})")
    if rain_level >= RiskLevel.MODERATE:
        reasons.append(f"Rain {rain_in_hr:.2f} in/hr ({rain_level.label})")
    if snow_level >= RiskLevel.MODERATE:
        reasons.append(f"Snow {snow_in_hr:.2f} in/hr ({snow_level.label})")

    for rule in LOAD_WIND_RULES:
        in_wind_band = wind_mph >= rule.min_wind_mph and (
            rule.max_wind_exclusive_mph is None or wind_mph < rule.max_wind_exclusive_mph
        )
        if in_wind_band and load_weight_lb > rule.min_load_strict_lb:
            escalated = max(final_level, rule.target_level)
            if escalated > final_level:
                final_level = escalated
                load_adjusted = True
                reasons.append(
                    f"Wind {wind_mph:.0f} mph ({wind_level.label}) + "
                    f"{load_weight_lb:,} lb load → {final_level.label}"
                )

    driving_condition = _pick_driving_condition(
        wind_level=wind_level,
        rain_level=rain_level,
        snow_level=snow_level,
        load_adjusted=load_adjusted,
        final_level=final_level,
    )

    return RiskResult(
        level=final_level,
        level_name=final_level.label,
        wind_level=wind_level,
        rain_level=rain_level,
        snow_level=snow_level,
        load_adjusted=load_adjusted,
        driving_condition=driving_condition,
        reasons=tuple(reasons),
    )


def _pick_driving_condition(
    *,
    wind_level: RiskLevel,
    rain_level: RiskLevel,
    snow_level: RiskLevel,
    load_adjusted: bool,
    final_level: RiskLevel,
) -> str:
    if final_level == RiskLevel.LOW:
        return "Clear"
    if load_adjusted:
        return "Wind + Load"
    candidates = [
        (wind_level, "Wind"),
        (snow_level, "Snow"),
        (rain_level, "Rain"),
    ]
    return max(candidates, key=lambda item: item[0])[1]
