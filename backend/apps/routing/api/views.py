"""DRF API views for health, geocoding, route analysis, and lazy corridor heatmap."""

from __future__ import annotations

from typing import ClassVar
from uuid import UUID

from django.db import connection
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.routing.api.exceptions import ApiError
from apps.routing.api.serializers import AnalyzeRequestSerializer
from apps.routing.domain.models import Coordinate
from apps.routing.providers.base import UpstreamServiceError, UpstreamTimeoutError
from apps.routing.services.analyzer import analyze_trip, get_or_build_heatmap
from apps.routing.services.factory import (
    get_geocoding_provider,
    get_routing_provider,
    get_weather_provider,
)


class AnalyzeRateThrottle(AnonRateThrottle):
    scope = "analyze"


class HealthzView(APIView):
    """Lightweight health check verifying database connectivity."""

    authentication_classes: ClassVar[list[type]] = []
    permission_classes: ClassVar[list[type]] = []

    def get(self, request: Request) -> Response:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return Response({"status": "ok"}, status=status.HTTP_200_OK)


class GeocodeAutocompleteView(APIView):
    """GET /api/geocode?q=... autocomplete proxy."""

    authentication_classes: ClassVar[list[type]] = []
    permission_classes: ClassVar[list[type]] = []

    def get(self, request: Request) -> Response:
        query = str(request.query_params.get("q", "")).strip()
        if len(query) < 2:
            raise ApiError(
                code="invalid_query",
                message="Query parameter 'q' must be at least 2 characters.",
                http_status=status.HTTP_400_BAD_REQUEST,
            )
        if len(query) > 256:
            raise ApiError(
                code="invalid_query",
                message="Query parameter 'q' must be 256 characters or fewer.",
                http_status=status.HTTP_400_BAD_REQUEST,
            )

        provider = get_geocoding_provider()
        try:
            places = provider.autocomplete(query, limit=5)
        except UpstreamTimeoutError as exc:
            raise ApiError(
                code="upstream_timeout",
                message=str(exc),
                http_status=status.HTTP_504_GATEWAY_TIMEOUT,
            ) from exc
        except UpstreamServiceError as exc:
            raise ApiError(
                code="upstream_error",
                message=str(exc),
                http_status=status.HTTP_502_BAD_GATEWAY,
            ) from exc

        return Response(
            {
                "suggestions": [
                    {
                        "id": p.id,
                        "name": p.name,
                        "full_name": p.full_name,
                        "lat": p.lat,
                        "lng": p.lng,
                    }
                    for p in places
                ]
            },
            status=status.HTTP_200_OK,
        )


class AnalyzeRouteView(APIView):
    """POST /api/analyze route discovery, weather scoring, and recommendation."""

    authentication_classes: ClassVar[list[type]] = []
    permission_classes: ClassVar[list[type]] = []
    throttle_classes: ClassVar[list[type]] = [AnalyzeRateThrottle]

    def post(self, request: Request) -> Response:
        serializer = AnalyzeRequestSerializer(data=request.data)
        if not serializer.is_valid():
            raise ApiError(
                code="validation_error",
                message="Invalid trip analysis request.",
                http_status=status.HTTP_422_UNPROCESSABLE_ENTITY,
                details=serializer.errors,
            )

        data = serializer.validated_data
        origin_data = data["origin"]
        dest_data = data["destination"]

        routing_provider = get_routing_provider()
        weather_provider, scenario = get_weather_provider()

        try:
            payload = analyze_trip(
                origin=Coordinate(lat=origin_data["lat"], lng=origin_data["lng"]),
                destination=Coordinate(lat=dest_data["lat"], lng=dest_data["lng"]),
                origin_label=origin_data["label"],
                destination_label=dest_data["label"],
                departure_utc=data["departure"],
                load_weight_lb=data["load_weight_lb"],
                interval_mi=int(data["interval_mi"]),
                routing_provider=routing_provider,
                weather_provider=weather_provider,
                weather_scenario=scenario,
            )
        except UpstreamTimeoutError as exc:
            raise ApiError(
                code="upstream_timeout",
                message=str(exc),
                http_status=status.HTTP_504_GATEWAY_TIMEOUT,
            ) from exc
        except UpstreamServiceError as exc:
            raise ApiError(
                code="upstream_error",
                message=str(exc),
                http_status=status.HTTP_502_BAD_GATEWAY,
            ) from exc

        return Response(payload, status=status.HTTP_200_OK)


class AnalysisHeatmapView(APIView):
    """GET /api/analyses/<id>/heatmap lazy 0-48h corridor grid endpoint."""

    authentication_classes: ClassVar[list[type]] = []
    permission_classes: ClassVar[list[type]] = []

    def get(self, request: Request, analysis_id: UUID) -> Response:
        weather_provider, scenario = get_weather_provider()
        try:
            payload = get_or_build_heatmap(
                analysis_id=analysis_id,
                weather_provider=weather_provider,
                weather_scenario=scenario,
            )
        except UpstreamTimeoutError as exc:
            raise ApiError(
                code="upstream_timeout",
                message=str(exc),
                http_status=status.HTTP_504_GATEWAY_TIMEOUT,
            ) from exc
        except UpstreamServiceError as exc:
            raise ApiError(
                code="upstream_error",
                message=str(exc),
                http_status=status.HTTP_502_BAD_GATEWAY,
            ) from exc

        return Response(payload, status=status.HTTP_200_OK)
