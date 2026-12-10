"""Smoke tests for /healthz and request ID middleware."""

import pytest
from django.test import Client


@pytest.mark.django_db
def test_healthz_returns_ok_and_request_id() -> None:
    client = Client()
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "X-Request-ID" in response.headers
