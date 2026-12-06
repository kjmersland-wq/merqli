"""Shared helpers for turning a verified body into a :class:`~merqli.types.WebhookEvent`."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from merqli.errors import WebhookFormatError
from merqli.types import ProviderName, WebhookEvent, idempotency_key_for

Mapper = Callable[[dict[str, Any]], WebhookEvent]
"""Provider-specific mapping from the verified payload to a normalized event (adapters, M3+)."""


def load_json_object(body: bytes, *, provider: str) -> dict[str, Any]:
    try:
        data = json.loads(body)
    except (UnicodeDecodeError, ValueError) as exc:
        raise WebhookFormatError("webhook body is not valid JSON", provider=provider) from exc
    if not isinstance(data, dict):
        raise WebhookFormatError("webhook body must be a JSON object", provider=provider)
    return data


def utc_from_epoch(seconds: int | float) -> datetime:
    return datetime.fromtimestamp(seconds, tz=UTC)


def utc_from_iso(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def as_id(value: object) -> str | None:
    if isinstance(value, str) and value:
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    return None


def build_event(
    provider: ProviderName,
    payload: dict[str, Any],
    *,
    body: bytes,
    event_id: str | None,
    occurred_at: datetime | None,
    mapper: Mapper | None,
) -> WebhookEvent:
    """Use the adapter ``mapper`` when given; otherwise return an ``unknown`` event with ``raw``."""
    if mapper is not None:
        return mapper(payload)
    return WebhookEvent(
        provider=provider,
        type="unknown",
        idempotency_key=idempotency_key_for(provider, event_id=event_id, raw_body=body),
        id=event_id,
        occurred_at=occurred_at,
        raw=payload,
    )
