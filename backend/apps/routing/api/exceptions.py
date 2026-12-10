"""Consistent DRF exception handling."""

from __future__ import annotations

import logging
from typing import Any

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


class ApiError(Exception):
    """Structured API error mapped cleanly to JSON responses."""

    def __init__(
        self,
        code: str,
        message: str,
        http_status: int = status.HTTP_400_BAD_REQUEST,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status
        self.details = details


def custom_exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    """Return `{error: {code, message, details}}` without leaking stack traces."""
    if isinstance(exc, ApiError):
        return Response(
            {"error": {"code": exc.code, "message": exc.message, "details": exc.details}},
            status=exc.http_status,
        )

    response = exception_handler(exc, context)
    if response is not None:
        code = getattr(exc, "default_code", "api_error")
        if response.status_code == status.HTTP_400_BAD_REQUEST:
            code = "validation_error"
        elif response.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
            code = "rate_limited"
        return Response(
            {
                "error": {
                    "code": str(code),
                    "message": "Request could not be processed.",
                    "details": response.data,
                }
            },
            status=response.status_code,
        )

    logger.exception("Unhandled exception in API view", exc_info=exc)
    return Response(
        {
            "error": {
                "code": "internal_error",
                "message": "An unexpected internal error occurred.",
                "details": None,
            }
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
