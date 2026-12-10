"""Database models for persisted route analyses (24h TTL)."""

from __future__ import annotations

import uuid
from datetime import timedelta

from django.db import models
from django.utils import timezone


def default_expiry() -> timezone.datetime:
    return timezone.now() + timedelta(hours=24)


class AnalysisRecord(models.Model):
    """Stores analyzed routes and corridor metadata for 24 hours."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(default=default_expiry, db_index=True)
    load_weight_lb = models.PositiveIntegerField()
    departure_utc = models.DateTimeField()
    response_json = models.JSONField()
    heatmap_context_json = models.JSONField()
    heatmap_cache_json = models.JSONField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)

    def is_expired(self) -> bool:
        return timezone.now() >= self.expires_at
