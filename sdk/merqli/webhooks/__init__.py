"""Webhook verification: standalone functions per scheme, raw body + headers + secret in."""

from __future__ import annotations

from datetime import datetime

from merqli.errors import (
    WebhookError,
    WebhookFormatError,
    WebhookSignatureError,
    WebhookTimestampError,
)
from merqli.types import WebhookEvent
from merqli.webhooks._common import Mapper
from merqli.webhooks.crypto import DEFAULT_TOLERANCE_SECONDS, HeadersLike, SecretLike
from merqli.webhooks.freemius import verify_freemius
from merqli.webhooks.paddle import verify_paddle
from merqli.webhooks.standard import verify_standard_webhook
from merqli.webhooks.stripe import verify_stripe

__all__ = [
    "DEFAULT_TOLERANCE_SECONDS",
    "WebhookError",
    "WebhookFormatError",
    "WebhookSignatureError",
    "WebhookTimestampError",
    "verify_freemius",
    "verify_paddle",
    "verify_standard_webhook",
    "verify_stripe",
    "verify_webhook",
]


def verify_webhook(
    provider: str,
    body: bytes,
    headers: HeadersLike,
    secret: SecretLike,
    *,
    tolerance: float | None = DEFAULT_TOLERANCE_SECONDS,
    now: float | datetime | None = None,
    mapper: Mapper | None = None,
) -> WebhookEvent:
    """Dispatch to the scheme for ``provider`` (``dodo|polar|stripe|paddle|freemius``)."""
    if provider == "stripe":
        return verify_stripe(body, headers, secret, tolerance=tolerance, now=now, mapper=mapper)
    if provider == "paddle":
        return verify_paddle(body, headers, secret, tolerance=tolerance, now=now, mapper=mapper)
    if provider == "freemius":
        return verify_freemius(body, headers, secret, mapper=mapper)
    if provider == "dodo":
        return verify_standard_webhook(
            body, headers, secret, provider="dodo", tolerance=tolerance, now=now, mapper=mapper
        )
    if provider == "polar":
        return verify_standard_webhook(
            body,
            headers,
            secret,
            provider="polar",
            tolerance=tolerance,
            now=now,
            legacy_key_fallback=True,
            mapper=mapper,
        )
    raise ValueError(f"no webhook scheme for provider {provider!r}")
