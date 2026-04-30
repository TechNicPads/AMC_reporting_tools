"""Retry helpers for transient Google / BigQuery network and auth failures."""

import logging
import time
from typing import Callable, Optional, Tuple, Type, TypeVar

import google.auth.exceptions
import requests.exceptions
import urllib3.exceptions
from google.api_core import exceptions as google_api_exceptions

logger = logging.getLogger(__name__)

T = TypeVar("T")

GOOGLE_TRANSIENT_ERRORS: Tuple[Type[BaseException], ...] = (
    google.auth.exceptions.TransportError,
    requests.exceptions.SSLError,
    requests.exceptions.ConnectionError,
    requests.exceptions.ChunkedEncodingError,
    urllib3.exceptions.ProtocolError,
    google_api_exceptions.DeadlineExceeded,
    google_api_exceptions.ServiceUnavailable,
    google_api_exceptions.GatewayTimeout,
    google_api_exceptions.InternalServerError,
    ConnectionResetError,
    BrokenPipeError,
    TimeoutError,
    ConnectionError,
)


def call_with_google_retries(
    fn: Callable[[], T],
    *,
    max_attempts: int = 8,
    base_delay_seconds: float = 10.0,
    operation_name: str = "Google API call",
) -> T:
    """
    Run ``fn`` and retry on transient SSL / OAuth / BigQuery errors.
    Uses exponential backoff on ``base_delay_seconds``.
    """
    last_exc: Optional[BaseException] = None
    for attempt in range(1, max_attempts + 1):
        try:
            return fn()
        except GOOGLE_TRANSIENT_ERRORS as exc:
            last_exc = exc
            if attempt >= max_attempts:
                logger.error("%s failed after %s attempts: %s", operation_name, max_attempts, exc)
                raise
            delay = base_delay_seconds * (2 ** (attempt - 1))
            logger.warning(
                "%s transient error (attempt %s/%s): %s. Retrying in %.0fs.",
                operation_name,
                attempt,
                max_attempts,
                exc,
                delay,
            )
            time.sleep(delay)
    assert last_exc is not None
    raise last_exc


def warm_application_default_credentials(
    *,
    max_attempts: int = 12,
    base_delay_seconds: float = 5.0,
) -> None:
    """
    Force one OAuth refresh for ADC before parallel threads run.

    Concurrent refreshes (BigQuery + Sheets + gRPC clients such as Secret Manager)
    can amplify TLS errors to oauth2.googleapis.com; warming reduces overlap.
    """
    from google.auth import default
    from google.auth.transport.requests import Request

    credentials, _ = default(scopes=["https://www.googleapis.com/auth/cloud-platform"])

    def _refresh() -> None:
        credentials.refresh(Request())

    call_with_google_retries(
        _refresh,
        max_attempts=max_attempts,
        base_delay_seconds=base_delay_seconds,
        operation_name="Google ADC refresh (startup warm-up)",
    )
