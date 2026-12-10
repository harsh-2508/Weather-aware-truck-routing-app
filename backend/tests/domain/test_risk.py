"""Parametrized unit tests for risk thresholds and load escalation rules (§3.5)."""

import pytest
from apps.routing.domain.models import RiskLevel
from apps.routing.domain.risk import classify_checkpoint_risk


class TestWindThresholds:
    @pytest.mark.parametrize(
        ("wind_mph", "expected"),
        [
            (0.0, RiskLevel.LOW),
            (24.99, RiskLevel.LOW),
            (25.0, RiskLevel.MODERATE),
            (34.99, RiskLevel.MODERATE),
            (35.0, RiskLevel.HIGH),
            (44.99, RiskLevel.HIGH),
            (45.0, RiskLevel.SEVERE),
            (54.99, RiskLevel.SEVERE),
            (55.0, RiskLevel.NO_TRAVEL),
            (80.0, RiskLevel.NO_TRAVEL),
        ],
    )
    def test_wind_boundaries(self, wind_mph: float, expected: RiskLevel) -> None:
        result = classify_checkpoint_risk(
            wind_mph=wind_mph,
            rain_in_hr=0.0,
            snow_in_hr=0.0,
            load_weight_lb=20_000,
        )
        assert result.wind_level == expected
        assert result.level == expected
        assert result.load_adjusted is False


class TestRainThresholds:
    @pytest.mark.parametrize(
        ("rain_in_hr", "expected"),
        [
            (0.0, RiskLevel.LOW),
            (0.09, RiskLevel.LOW),
            (0.10, RiskLevel.MODERATE),
            (0.24, RiskLevel.MODERATE),
            (0.25, RiskLevel.HIGH),
            (0.49, RiskLevel.HIGH),
            (0.50, RiskLevel.SEVERE),
            (0.99, RiskLevel.SEVERE),
            (1.00, RiskLevel.SEVERE),  # strict >1.00 rule
            (1.01, RiskLevel.NO_TRAVEL),
            (2.50, RiskLevel.NO_TRAVEL),
        ],
    )
    def test_rain_boundaries(self, rain_in_hr: float, expected: RiskLevel) -> None:
        result = classify_checkpoint_risk(
            wind_mph=5.0,
            rain_in_hr=rain_in_hr,
            snow_in_hr=0.0,
            load_weight_lb=20_000,
        )
        assert result.rain_level == expected
        assert result.level == expected


class TestSnowThresholds:
    @pytest.mark.parametrize(
        ("snow_in_hr", "expected"),
        [
            (0.0, RiskLevel.LOW),
            (0.49, RiskLevel.LOW),
            (0.50, RiskLevel.MODERATE),
            (0.99, RiskLevel.MODERATE),
            (1.00, RiskLevel.HIGH),
            (1.99, RiskLevel.HIGH),
            (2.00, RiskLevel.SEVERE),
            (3.00, RiskLevel.SEVERE),  # strict >3.0 rule
            (3.01, RiskLevel.NO_TRAVEL),
            (5.00, RiskLevel.NO_TRAVEL),
        ],
    )
    def test_snow_boundaries(self, snow_in_hr: float, expected: RiskLevel) -> None:
        result = classify_checkpoint_risk(
            wind_mph=5.0,
            rain_in_hr=0.0,
            snow_in_hr=snow_in_hr,
            load_weight_lb=20_000,
        )
        assert result.snow_level == expected
        assert result.level == expected


class TestLoadEscalationAndCombination:
    @pytest.mark.parametrize(
        ("wind_mph", "rain", "snow", "load_lb", "expected_level", "expected_adjusted"),
        [
            # 35 <= wind < 45 and load > 40,000 -> at least SEVERE (strict > 40,000)
            (35.0, 0.0, 0.0, 40_000, RiskLevel.HIGH, False),
            (35.0, 0.0, 0.0, 40_001, RiskLevel.SEVERE, True),
            (44.9, 0.0, 0.0, 80_000, RiskLevel.SEVERE, True),
            # 45 <= wind < 55 and load > 30,000 -> NO_TRAVEL (strict > 30,000)
            (45.0, 0.0, 0.0, 30_000, RiskLevel.SEVERE, False),
            (45.0, 0.0, 0.0, 30_001, RiskLevel.NO_TRAVEL, True),
            (47.0, 0.0, 0.0, 36_000, RiskLevel.NO_TRAVEL, True),
            # wind >= 55 -> NO_TRAVEL regardless of load
            (55.0, 0.0, 0.0, 1_000, RiskLevel.NO_TRAVEL, False),
            (55.0, 0.0, 0.0, 80_000, RiskLevel.NO_TRAVEL, False),
            # Escalation never lowers a higher precipitation condition
            (36.0, 1.2, 0.0, 45_000, RiskLevel.NO_TRAVEL, False),
            (36.0, 0.6, 0.0, 45_000, RiskLevel.SEVERE, False),
            # Max across wind/rain/snow
            (10.0, 0.30, 2.50, 20_000, RiskLevel.SEVERE, False),
        ],
    )
    def test_load_rules_and_max_of_conditions(
        self,
        wind_mph: float,
        rain: float,
        snow: float,
        load_lb: int,
        expected_level: RiskLevel,
        expected_adjusted: bool,
    ) -> None:
        result = classify_checkpoint_risk(
            wind_mph=wind_mph,
            rain_in_hr=rain,
            snow_in_hr=snow,
            load_weight_lb=load_lb,
        )
        assert result.level == expected_level
        assert result.load_adjusted is expected_adjusted

    def test_human_readable_reason_for_load_escalation(self) -> None:
        result = classify_checkpoint_risk(
            wind_mph=47.0,
            rain_in_hr=0.0,
            snow_in_hr=0.0,
            load_weight_lb=36_000,
        )
        assert result.level == RiskLevel.NO_TRAVEL
        assert any("47 mph" in r and "36,000 lb" in r and "No Travel" in r for r in result.reasons)
