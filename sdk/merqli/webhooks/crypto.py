"""Small shared primitives: HMAC, constant-time compare, timestamp tolerance, header access."""

from __future__ import annotations

import hashlib
import hmac
import time
from collections.abc import Iterable, Mapping
from datetime import datetime

from pydantic import SecretStr

from merqli.errors import WebhookFormatError, WebhookTimestampError

DEFAULT_TOLERANCE_SECONDS = 300.0
"""Default replay window (5 minutes) for schemes that sign a timestamp."""

HeadersLike = Mapping[str, str] | Iterable[tuple[str, str]]
SecretLike = str | bytes | SecretStr


def hmac_sha256(key: bytes, message: bytes) -> bytes:
    return hmac.new(key, message, hashlib.sha256).digest()


def constant_time_equal(a: str | bytes, b: str | bytes) -> bool:
    """Timing-safe equality for signatures (works for ``str`` of any characters)."""
    left = a.encode("utf-8") if isinstance(a, str) else a
    right = b.encode("utf-8") if isinstance(b, str) else b
    return hmac.compare_digest(left, right)


def secret_text(secret: SecretLike) -> str:
    """The secret as ``str``. Raises ``ValueError`` (a configuration error) if empty."""
    if isinstance(secret, SecretStr):
        value = secret.get_secret_value()
    elif isinstance(secret, bytes):
        value = secret.decode("utf-8")
    else:
        value = secret
    if not value:
        raise ValueError("webhook secret is empty")
    return value


def body_bytes(body: bytes | bytearray | memoryview) -> bytes:
    """Return the raw body as ``bytes``. A ``str`` is refused: signatures cover exact bytes."""
    if isinstance(body, str):
        raise TypeError(
            "webhook body must be the raw request bytes, not str "
            "(a decoded or re-serialized body will not match the signature)"
        )
    return bytes(body)


def now_seconds(now: float | datetime | None) -> float:
    if now is None:
        return time.time()
    if isinstance(now, datetime):
        if now.tzinfo is None:
            raise ValueError("now must be timezone-aware")
        return now.timestamp()
    return float(now)


def check_timestamp(
    timestamp: int,
    *,
    now: float,
    tolerance: float | None,
    provider: str | None,
) -> None:
    """Reject timestamps further than ``tolerance`` seconds from ``now`` in either direction.

    ``tolerance=None`` disables the check (not recommended: it removes replay protection).
    """
    if tolerance is None:
        return
    if tolerance <= 0:
        raise ValueError("tolerance must be positive, or None to disable the check")
    age = now - timestamp
    if abs(age) > tolerance:
        direction = "too old" if age > 0 else "too far in the future"
        raise WebhookTimestampError(
            f"webhook timestamp is {direction} (outside the {tolerance:g}s tolerance)",
            age_seconds=age,
            tolerance=tolerance,
            provider=provider,
        )


def _lowered(headers: HeadersLike) -> dict[str, str]:
    pairs = headers.items() if isinstance(headers, Mapping) else headers
    out: dict[str, str] = {}
    for key, value in pairs:
        out.setdefault(key.lower(), value)  # first occurrence wins
    return out


def get_header(headers: HeadersLike, *names: str) -> str | None:
    """Case-insensitive lookup; the first of ``names`` that is present wins."""
    lowered = _lowered(headers)
    for name in names:
        value = lowered.get(name.lower())
        if value is not None:
            return value
    return None


def require_header(headers: HeadersLike, *names: str, provider: str | None) -> str:
    value = get_header(headers, *names)
    if value is None or not value.strip():
        raise WebhookFormatError(f"missing required header {names[0]}", provider=provider)
    return value.strip()


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
