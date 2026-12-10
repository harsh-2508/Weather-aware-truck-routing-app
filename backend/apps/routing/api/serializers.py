"""DRF input validation serializers for /api/geocode and /api/analyze."""

from __future__ import annotations

from datetime import UTC, timedelta
from typing import Any

from django.conf import settings
from django.utils import timezone
from rest_framework import serializers

from apps.routing.domain.geo import haversine_miles
from apps.routing.domain.models import Coordinate


class WaypointInputSerializer(serializers.Serializer):
    label = serializers.CharField(max_length=300)
    lat = serializers.FloatField(min_value=-90.0, max_value=90.0)
    lng = serializers.FloatField(min_value=-180.0, max_value=180.0)


class AnalyzeRequestSerializer(serializers.Serializer):
    origin = WaypointInputSerializer()
    destination = WaypointInputSerializer()
    departure = serializers.DateTimeField()
    load_weight_lb = serializers.IntegerField(min_value=1, max_value=100_000)
    interval_mi = serializers.ChoiceField(choices=[10, 25, 50], default=25)

    def validate_departure(self, value: Any) -> Any:
        if value.tzinfo is None:
            raise serializers.ValidationError(
                "Departure datetime must include a UTC offset (ISO 8601)."
            )
        dep_utc = value.astimezone(UTC)
        now_utc = timezone.now().astimezone(UTC)
        if dep_utc < now_utc - timedelta(hours=1):
            raise serializers.ValidationError(
                "Departure time cannot be more than 1 hour in the past."
            )
        horizon_days = int(getattr(settings, "FORECAST_HORIZON_DAYS", 7))
        if dep_utc > now_utc + timedelta(days=horizon_days):
            raise serializers.ValidationError(
                f"Departure time must be within the {horizon_days}-day forecast horizon."
            )
        return dep_utc

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        o = attrs["origin"]
        d = attrs["destination"]
        dist_mi = haversine_miles(
            Coordinate(lat=o["lat"], lng=o["lng"]),
            Coordinate(lat=d["lat"], lng=d["lng"]),
        )
        if dist_mi < 1.0:
            raise serializers.ValidationError(
                "Origin and destination must be at least 1 mile apart."
            )
        return attrs
