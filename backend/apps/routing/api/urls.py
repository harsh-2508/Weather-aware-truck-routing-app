"""API URL routing."""

from django.urls import path

from apps.routing.api.views import (
    AnalysisHeatmapView,
    AnalyzeRouteView,
    GeocodeAutocompleteView,
)

urlpatterns = [
    path("geocode", GeocodeAutocompleteView.as_view(), name="geocode"),
    path("analyze", AnalyzeRouteView.as_view(), name="analyze"),
    path(
        "analyses/<uuid:analysis_id>/heatmap",
        AnalysisHeatmapView.as_view(),
        name="analysis-heatmap",
    ),
]
