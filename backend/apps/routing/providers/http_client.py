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
            retry_after = _parse_rate_limit_wait(response.headers)
            logger.warning(
                "Upstream rate limit (429) from %s (wait=%.1fs)", provider_name, retry_after
            )
            if attempt < MAX_RETRIES and retry_after <= 8.0:
                time.sleep(retry_after)
                continue
            wait_str = _format_wait_duration(retry_after)
            extra = (
                " (shared hosting IP limit; set OPEN_METEO_API_KEY or retry later)"
                if retry_after > 120 and provider_name == "Open-Meteo"
                else ""
            )
            raise UpstreamServiceError(
                f"{provider_name} rate limit reached. Please retry in ~{wait_str}{extra}."
            )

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


def _format_wait_duration(seconds: float) -> str:
    total_s = max(1, int(round(seconds)))
    if total_s < 60:
        return f"{total_s}s"
    mins = total_s // 60
    if mins < 60:
        return f"{mins}m"
    hours = mins // 60
    rem_mins = mins % 60
    return f"{hours}h {rem_mins}m" if rem_mins else f"{hours}h"


def _parse_rate_limit_wait(headers: httpx.Headers) -> float:
    retry_after = headers.get("Retry-After")
    if retry_after:
        try:
            return max(0.5, float(retry_after))
        except ValueError:
            pass
    reset_ts = headers.get("X-RateLimit-Reset")
    if reset_ts:
        try:
            wait = float(reset_ts) - time.time() + 0.5
            if 0.5 <= wait <= 65.0:
                return wait
        except ValueError:
            pass
    return 2.0
