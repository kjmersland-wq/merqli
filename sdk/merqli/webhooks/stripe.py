"""Stripe: ``Stripe-Signature: t=<unix>,v1=<hex>[,v1=<hex>...]``; signed payload ``{t}.{body}``.

HMAC-SHA256 keyed with the endpoint secret used verbatim (the whole ``whsec_...`` string as UTF-8
bytes, not base64-decoded). Docs: https://docs.stripe.com/webhooks#verify-manually
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from merqli.errors import WebhookFormatError, WebhookSignatureError
from merqli.types import ProviderName, WebhookEvent
from merqli.webhooks._common import Mapper, as_id, build_event, load_json_object, utc_from_epoch
from merqli.webhooks.crypto import (
    DEFAULT_TOLERANCE_SECONDS,
    HeadersLike,
    SecretLike,
    body_bytes,
    check_timestamp,
    constant_time_equal,
    hmac_sha256,
    now_seconds,
    require_header,
    secret_text,
)

PROVIDER: ProviderName = "stripe"
HEADER = "stripe-signature"


def stripe_signature(secret: SecretLike, body: bytes, timestamp: int) -> str:
    """Build a valid ``Stripe-Signature`` header value (used by ``sign_webhook``)."""
    key = secret_text(secret).encode("utf-8")
    digest = hmac_sha256(key, str(timestamp).encode() + b"." + body).hex()
    return f"t={timestamp},v1={digest}"


def _parse_header(value: str) -> tuple[int, list[str]]:
    timestamp: int | None = None
    signatures: list[str] = []
    for part in value.split(","):
        key, sep, val = part.strip().partition("=")
        if not sep:
            continue
        if key == "t" and val.isascii() and val.isdigit():
            timestamp = int(val)
        elif key == "v1":
            signatures.append(val)
    if timestamp is None or not signatures:
        raise WebhookFormatError("malformed Stripe-Signature header", provider=PROVIDER)
    return timestamp, signatures


def verify_stripe(
    body: bytes,
    headers: HeadersLike,
    secret: SecretLike,
    *,
    tolerance: float | None = DEFAULT_TOLERANCE_SECONDS,
    now: float | datetime | None = None,
    mapper: Mapper | None = None,
) -> WebhookEvent:
    """Verify a Stripe webhook against the raw ``body`` and return the parsed event.

    The signature is checked before the timestamp. Any matching ``v1`` value is accepted
    (secret rotation). Raises :class:`~merqli.errors.WebhookError` subclasses on failure.
    """
    raw = body_bytes(body)
    timestamp, candidates = _parse_header(require_header(headers, HEADER, provider=PROVIDER))
    expected = hmac_sha256(
        secret_text(secret).encode("utf-8"), str(timestamp).encode() + b"." + raw
    ).hex()
    matched = False
    for candidate in candidates:  # no early exit: constant work per candidate
        matched |= constant_time_equal(candidate.lower(), expected)
    if not matched:
        raise WebhookSignatureError("no matching Stripe signature", provider=PROVIDER)
    check_timestamp(timestamp, now=now_seconds(now), tolerance=tolerance, provider=PROVIDER)

    payload: dict[str, Any] = load_json_object(raw, provider=PROVIDER)
    created = payload.get("created")
    occurred = (
        utc_from_epoch(created)
        if isinstance(created, int) and not isinstance(created, bool)
        else None
    )
    return build_event(
        PROVIDER,
        payload,
        body=raw,
        event_id=as_id(payload.get("id")),
        occurred_at=occurred,
        mapper=mapper,
    )
