"""Root URL configuration."""

from apps.routing.api.views import HealthzView
from django.urls import include, path

urlpatterns = [
    path("healthz", HealthzView.as_view(), name="healthz"),
    path("api/", include("apps.routing.api.urls")),
]
