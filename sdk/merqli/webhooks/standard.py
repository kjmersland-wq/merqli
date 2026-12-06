"""Standard Webhooks (Dodo Payments, Polar): https://www.standardwebhooks.com

Headers ``webhook-id``, ``webhook-timestamp``, ``webhook-signature`` (space separated
``v1,<base64>`` entries). Signed payload ``{id}.{timestamp}.{body}``, HMAC-SHA256, base64.
Key: the secret with ``whsec_`` stripped, base64-decoded. Polar secrets created before the
Standard Webhooks key change use the UTF-8 bytes of the full secret; ``legacy_key_fallback``
tries that key as well.
"""

from __future__ import annotations

import base64
import binascii
from datetime import datetime
from typing import Literal

from merqli.errors import WebhookFormatError, WebhookSignatureError
from merqli.types import WebhookEvent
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

StandardProvider = Literal["dodo", "polar", "testing"]
PREFIX = "whsec_"


def _keys(secret: SecretLike, *, legacy_key_fallback: bool) -> list[bytes]:
    text = secret_text(secret)
    keys: list[bytes] = []
    stripped = text[len(PREFIX) :] if text.startswith(PREFIX) else text
    try:
        keys.append(base64.b64decode(stripped, validate=True))
    except (binascii.Error, ValueError):
        if not legacy_key_fallback:
            raise ValueError("webhook secret is not a valid Standard Webhooks secret") from None
    if legacy_key_fallback:
        keys.append(text.encode("utf-8"))
    return keys


def standard_signature(
    secret: SecretLike, body: bytes, *, msg_id: str, timestamp: int, legacy_key: bool = False
) -> str:
    """Build a ``webhook-signature`` value (used by ``sign_webhook``)."""
    key = _keys(secret, legacy_key_fallback=legacy_key)[-1 if legacy_key else 0]
    signed = f"{msg_id}.{timestamp}.".encode() + body
    return "v1," + base64.b64encode(hmac_sha256(key, signed)).decode()


def verify_standard_webhook(
    body: bytes,
    headers: HeadersLike,
    secret: SecretLike,
    *,
    provider: StandardProvider = "dodo",
    tolerance: float | None = DEFAULT_TOLERANCE_SECONDS,
    now: float | datetime | None = None,
    legacy_key_fallback: bool = False,
    mapper: Mapper | None = None,
) -> WebhookEvent:
    """Verify a Standard Webhooks message against the raw ``body``.

    Accepts the ``webhook-*`` headers (``svix-*`` too, as Standard Webhooks senders predate the
    rename). Signature before timestamp; the timestamp window applies in both directions.
    """
    raw = body_bytes(body)
    msg_id = require_header(headers, "webhook-id", "svix-id", provider=provider)
    ts_text = require_header(headers, "webhook-timestamp", "svix-timestamp", provider=provider)
    sig_header = require_header(headers, "webhook-signature", "svix-signature", provider=provider)
    if not (ts_text.isascii() and ts_text.isdigit()):
        raise WebhookFormatError("malformed webhook-timestamp header", provider=provider)
    timestamp = int(ts_text)

    signed = f"{msg_id}.{timestamp}.".encode() + raw
    expected = [
        base64.b64encode(hmac_sha256(key, signed)).decode()
        for key in _keys(secret, legacy_key_fallback=legacy_key_fallback)
    ]
    matched = False
    for entry in sig_header.split():
        version, sep, value = entry.partition(",")
        if not sep or version != "v1":
            continue
        for candidate in expected:
            matched |= constant_time_equal(value, candidate)
    if not matched:
        raise WebhookSignatureError("no matching webhook signature", provider=provider)
    check_timestamp(timestamp, now=now_seconds(now), tolerance=tolerance, provider=provider)

    payload = load_json_object(raw, provider=provider)
    return build_event(
        provider,
        payload,
        body=raw,
        event_id=as_id(msg_id),
        occurred_at=utc_from_epoch(timestamp),
        mapper=mapper,
    )
