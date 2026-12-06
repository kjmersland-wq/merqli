"""Paddle Billing: ``Paddle-Signature: ts=<unix>;h1=<hex>[;h1=<hex>...]``.

Signed payload ``{ts}:{body}``, HMAC-SHA256 hex, keyed with the endpoint secret key verbatim.
Paddle's own SDK defaults to a 5s tolerance; we default to 300s like the other schemes, and the
caller may tighten it. Docs: https://developer.paddle.com/webhooks/signature-verification
"""

from __future__ import annotations

from datetime import datetime

from merqli.errors import WebhookFormatError, WebhookSignatureError
from merqli.types import ProviderName, WebhookEvent
from merqli.webhooks._common import Mapper, as_id, build_event, load_json_object, utc_from_iso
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

PROVIDER: ProviderName = "paddle"
HEADER = "paddle-signature"


def paddle_signature(secret: SecretLike, body: bytes, timestamp: int) -> str:
    """Build a valid ``Paddle-Signature`` header value (used by ``sign_webhook``)."""
    key = secret_text(secret).encode("utf-8")
    digest = hmac_sha256(key, str(timestamp).encode() + b":" + body).hex()
    return f"ts={timestamp};h1={digest}"


def _parse_header(value: str) -> tuple[int, list[str]]:
    timestamp: int | None = None
    signatures: list[str] = []
    for part in value.split(";"):
        key, sep, val = part.strip().partition("=")
        if not sep:
            continue
        if key == "ts" and val.isascii() and val.isdigit():
            timestamp = int(val)
        elif key == "h1":
            signatures.append(val)
    if timestamp is None or not signatures:
        raise WebhookFormatError("malformed Paddle-Signature header", provider=PROVIDER)
    return timestamp, signatures


def verify_paddle(
    body: bytes,
    headers: HeadersLike,
    secret: SecretLike,
    *,
    tolerance: float | None = DEFAULT_TOLERANCE_SECONDS,
    now: float | datetime | None = None,
    mapper: Mapper | None = None,
) -> WebhookEvent:
    """Verify a Paddle webhook against the raw ``body`` (signature first, then timestamp)."""
    raw = body_bytes(body)
    timestamp, candidates = _parse_header(require_header(headers, HEADER, provider=PROVIDER))
    expected = hmac_sha256(
        secret_text(secret).encode("utf-8"), str(timestamp).encode() + b":" + raw
    ).hex()
    matched = False
    for candidate in candidates:
        matched |= constant_time_equal(candidate.lower(), expected)
    if not matched:
        raise WebhookSignatureError("no matching Paddle signature", provider=PROVIDER)
    check_timestamp(timestamp, now=now_seconds(now), tolerance=tolerance, provider=PROVIDER)

    payload = load_json_object(raw, provider=PROVIDER)
    return build_event(
        PROVIDER,
        payload,
        body=raw,
        event_id=as_id(payload.get("event_id")),
        occurred_at=utc_from_iso(payload.get("occurred_at")),
        mapper=mapper,
    )
