"""Pure domain dataclasses and enums (no Django or HTTP dependencies)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum


class RiskLevel(IntEnum):
    """Discrete safety risk tiers from §3.5."""

    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return _LEVEL_LABELS[self]

    @property
    def key(self) -> str:
        return _LEVEL_KEYS[self]


_LEVEL_LABELS: dict[RiskLevel, str] = {
    RiskLevel.LOW: "Low",
    RiskLevel.MODERATE: "Moderate",
    RiskLevel.HIGH: "High",
    RiskLevel.SEVERE: "Severe",
    RiskLevel.NO_TRAVEL: "No Travel",
}

_LEVEL_KEYS: dict[RiskLevel, str] = {
    RiskLevel.LOW: "low",
    RiskLevel.MODERATE: "moderate",
    RiskLevel.HIGH: "high",
    RiskLevel.SEVERE: "severe",
    RiskLevel.NO_TRAVEL: "no_travel",
}


@dataclass(frozen=True, slots=True)
class Coordinate:
    """WGS84 geographic point."""

    lat: float
    lng: float


@dataclass(frozen=True, slots=True)
class GeocodedPlace:
    """Normalized geocoding autocomplete suggestion."""

    id: str
    name: str
    full_name: str
    lat: float
    lng: float


@dataclass(frozen=True, slots=True)
class RawRoute:
    """Provider-normalized route geometry and per-segment annotations."""

    id: str
    via: str
    coordinates: list[Coordinate]
    segment_distances_m: list[float]
    segment_durations_s: list[float]
    total_distance_m: float
    total_duration_s: float


@dataclass(frozen=True, slots=True)
class WeatherObservation:
    """Hourly forecast sample matched to a checkpoint's ETA."""

    wind_mph: float
    gust_mph: float
    rain_in_hr: float
    snow_in_hr: float
    forecast_hour: str
    extrapolated: bool
    timezone: str


@dataclass(frozen=True, slots=True)
class RiskResult:
    """Risk classification outcome for a single checkpoint or grid hour."""

    level: RiskLevel
    level_name: str
    wind_level: RiskLevel
    rain_level: RiskLevel
    snow_level: RiskLevel
    load_adjusted: bool
    driving_condition: str
    reasons: tuple[str, ...]


@dataclass(slots=True)
class Checkpoint:
    """Route checkpoint with interpolated ETA, weather, and scored risk."""

    index: int
    mile: float
    lat: float
    lng: float
    eta_utc: datetime
    eta_local: str
    timezone: str
    weather: WeatherObservation | None = None
    risk: RiskResult | None = None


@dataclass(frozen=True, slots=True)
class RiskFeatureSegment:
    """GeoJSON-ready route sub-polyline colored by its owning checkpoint's risk level."""

    coordinates: list[list[float]]
    level: int
    level_name: str


@dataclass(frozen=True, slots=True)
class RouteSummary:
    """Aggregate mile-weighted risk and timing summary for a route."""

    miles_by_level: dict[str, float]
    avg_risk: float
    max_risk: int
    max_risk_name: str
    checkpoint_counts: dict[str, int]
    worst_checkpoint_index: int
    worst_checkpoint_mile: float
    worst_condition: str
    has_no_travel: bool
    distance_mi: float
    duration_s: float
    depart_utc: datetime
    arrive_utc: datetime
    depart_local: str
    arrive_local: str


@dataclass(slots=True)
class AnalyzedRoute:
    """Complete scored route returned by the analysis service."""

    id: str
    label: str
    via: str
    distance_mi: float
    duration_s: float
    depart_utc: datetime
    arrive_utc: datetime
    depart_local: str
    arrive_local: str
    geometry_coords: list[list[float]]
    risk_segments: list[RiskFeatureSegment]
    summary: RouteSummary
    checkpoints: list[Checkpoint] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class RankingEntry:
    """Ranked route with tie-break metrics and separating criterion."""

    route_id: str
    label: str
    rank: int
    no_travel_miles: float
    severe_miles: float
    high_miles: float
    avg_risk_rounded: float
    duration_s: float
    separating_criterion: str | None


@dataclass(frozen=True, slots=True)
class Recommendation:
    """Recommended route decision, explanation, and full ranking."""

    recommended_route_id: str
    recommended_label: str
    status: str
    reason: str
    message: str | None
    ranking: list[RankingEntry]
