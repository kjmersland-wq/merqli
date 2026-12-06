"""Freemius: ``X-Signature`` = hex HMAC-SHA256 of the raw body, keyed with the product secret key.

The scheme signs the body only: there is no timestamp, so there is **no replay protection** from
the signature. Deduplicate with the idempotency key (the event ``id``, else a body hash).
"""

from __future__ import annotations

from merqli.errors import WebhookSignatureError
from merqli.types import ProviderName, WebhookEvent
from merqli.webhooks._common import Mapper, as_id, build_event, load_json_object, utc_from_iso
from merqli.webhooks.crypto import (
    HeadersLike,
    SecretLike,
    body_bytes,
    constant_time_equal,
    hmac_sha256,
    require_header,
    secret_text,
)

PROVIDER: ProviderName = "freemius"
HEADER = "x-signature"


def freemius_signature(secret: SecretLike, body: bytes) -> str:
    """Build a valid ``X-Signature`` value (used by ``sign_webhook``)."""
    return hmac_sha256(secret_text(secret).encode("utf-8"), body).hex()


def verify_freemius(
    body: bytes,
    headers: HeadersLike,
    secret: SecretLike,
    *,
    mapper: Mapper | None = None,
) -> WebhookEvent:
    """Verify a Freemius webhook against the raw ``body``."""
    raw = body_bytes(body)
    provided = require_header(headers, HEADER, provider=PROVIDER)
    expected = freemius_signature(secret, raw)
    if not constant_time_equal(provided.lower(), expected):
        raise WebhookSignatureError("no matching Freemius signature", provider=PROVIDER)

    payload = load_json_object(raw, provider=PROVIDER)
    return build_event(
        PROVIDER,
        payload,
        body=raw,
        event_id=as_id(payload.get("id")),
        occurred_at=utc_from_iso(payload.get("created")),
        mapper=mapper,
    )
