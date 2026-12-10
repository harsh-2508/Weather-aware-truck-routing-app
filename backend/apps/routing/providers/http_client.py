"""Resilient httpx helper with 8s timeout, 2 retries, backoff, and 429 handling."""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from apps.routing.providers.base import UpstreamServiceError, UpstreamTimeoutError

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT_S = 8.0
MAX_RETRIES = 2


def get_json_with_retry(
    client: httpx.Client,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    provider_name: str,
) -> Any:
    """Perform GET with timeout, 2 retries with backoff, and 429 Retry-After support."""
    last_exc: Exception | None = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            response = client.get(url, params=params, timeout=DEFAULT_TIMEOUT_S)
        except httpx.TimeoutException as exc:
            last_exc = exc
            logger.warning(
                "Upstream timeout from %s (attempt %d/%d)",
                provider_name,
                attempt + 1,
                MAX_RETRIES + 1,
            )
            if attempt < MAX_RETRIES:
                time.sleep(0.4 * (2**attempt))
                continue
            raise UpstreamTimeoutError(f"{provider_name} request timed out.") from exc
        except httpx.HTTPError as exc:
            last_exc = exc
            logger.warning(
                "Upstream transport error from %s (attempt %d/%d): %s",
                provider_name,
                attempt + 1,
                MAX_RETRIES + 1,
                exc,
            )
            if attempt < MAX_RETRIES:
                time.sleep(0.4 * (2**attempt))
                continue
            raise UpstreamServiceError(f"{provider_name} request failed.") from exc

        if response.status_code == 429:
            retry_after = _parse_retry_after(response.headers.get("Retry-After"))
            logger.warning("Upstream rate limit (429) from %s", provider_name)
            if attempt < MAX_RETRIES:
                time.sleep(retry_after)
                continue
            raise UpstreamServiceError(f"{provider_name} rate limit exceeded.")

        if response.status_code >= 500:
            logger.warning(
                "Upstream %d from %s (attempt %d/%d)",
                response.status_code,
                provider_name,
                attempt + 1,
                MAX_RETRIES + 1,
            )
            if attempt < MAX_RETRIES:
                time.sleep(0.4 * (2**attempt))
                continue
            raise UpstreamServiceError(f"{provider_name} returned status {response.status_code}.")

        if response.status_code >= 400:
            raise UpstreamServiceError(
                f"{provider_name} rejected request (status {response.status_code})."
            )

        try:
            return response.json()
        except ValueError as exc:
            raise UpstreamServiceError(f"{provider_name} returned invalid JSON.") from exc

    raise UpstreamServiceError(f"{provider_name} request failed.") from last_exc


def _parse_retry_after(header_value: str | None) -> float:
    if not header_value:
        return 0.6
    try:
        return max(0.2, min(2.0, float(header_value)))
    except ValueError:
        return 0.6
