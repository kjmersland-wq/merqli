"""The neutral event format of the testing provider: build payloads and map them to events.

Real providers send their own JSON; their mappers arrive with the adapters (Milestones 3-7). Until
then ``merqli simulate`` and the generated receiver speak this small format, signed with the real
scheme of a real provider, so signature verification is exercised for real.

Payload::

    {"id": "evt_...", "type": "<one of the normalized event types>", "created": <epoch seconds>,
     "data": {...}}

``data`` per type: see ``_build`` below. ``order_id`` in a refund is the id of the purchase it
refunds (the checkout id in the testing format).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, cast

from merqli.errors import WebhookFormatError
from merqli.money import Money
from merqli.types import (
    EVENT_TYPES,
    AmountBreakdown,
    Checkout,
    Entitlement,
    EventType,
    Order,
    Refund,
    Subscription,
    WebhookEvent,
    idempotency_key_for,
)

__all__ = ["build_payload", "testing_mapper"]


def _iso(epoch: int) -> str:
    return datetime.fromtimestamp(epoch, tz=UTC).isoformat()


def build_payload(event_type: str, event_id: str, created: int, **data: Any) -> dict[str, Any]:
    """A testing-format payload. ``data`` keys depend on ``event_type`` (see ``testing_mapper``)."""
    return {"id": event_id, "type": event_type, "created": created, "data": data}


def _money(raw: object) -> Money:
    if not isinstance(raw, dict):
        raise WebhookFormatError("amount must be an object", provider="testing")
    return Money(amount=int(raw["amount"]), currency=str(raw["currency"]))


def testing_mapper(payload: dict[str, Any]) -> WebhookEvent:
    """Map a testing-format payload to a normalized :class:`~merqli.types.WebhookEvent`."""
    try:
        return _map(payload)
    except WebhookFormatError:
        raise
    except (KeyError, TypeError, ValueError) as exc:
        raise WebhookFormatError("invalid testing event payload", provider="testing") from exc


def _map(payload: dict[str, Any]) -> WebhookEvent:
    event_id = str(payload["id"])
    created = int(payload["created"])
    raw_type = str(payload["type"])
    kind = cast(EventType, raw_type if raw_type in EVENT_TYPES else "unknown")
    d: dict[str, Any] = payload.get("data") or {}
    base: dict[str, Any] = {
        "provider": "testing",
        "idempotency_key": idempotency_key_for("testing", event_id=event_id),
        "id": event_id,
        "occurred_at": datetime.fromtimestamp(created, tz=UTC),
        "raw": payload,
    }
    meta = {str(k): str(v) for k, v in (d.get("metadata") or {}).items()}
    if kind == "checkout.completed":
        checkout = Checkout(
            id=str(d["id"]),
            provider="testing",
            status="complete",
            customer_id=d.get("customer_id"),
            price_id=d.get("price_id"),
            metadata=meta,
        )
        return WebhookEvent(type=kind, checkout=checkout, **base)
    if kind == "order.paid":
        order = Order(
            id=str(d["id"]),
            provider="testing",
            status="paid",
            amounts=AmountBreakdown(seller_of_record="provider", gross=_money(d["gross"])),
            customer_id=d.get("customer_id"),
        )
        return WebhookEvent(type=kind, order=order, **base)
    if kind.startswith("subscription."):
        end = d.get("current_period_end")
        sub = Subscription(
            id=str(d["id"]),
            provider="testing",
            customer_id=str(d["customer_id"]),
            status=d["status"],
            cancel_at_period_end=bool(d.get("cancel_at_period_end", False)),
            current_period_end=datetime.fromisoformat(end) if end else None,
            metadata=meta,
        )
        return WebhookEvent(type=kind, subscription=sub, **base)
    if kind == "license.issued":
        ent = Entitlement(
            id=str(d["id"]),
            provider="testing",
            status=d.get("status", "active"),
            customer_id=d.get("customer_id"),
            product_id=d.get("product_id"),
            metadata=meta,
        )
        return WebhookEvent(type=kind, entitlement=ent, **base)
    if kind == "refund.created":
        refund = Refund(
            id=str(d["id"]),
            provider="testing",
            amount=_money(d["amount"]),
            order_id=d.get("order_id"),
            initiated_by=d.get("initiated_by"),
        )
        return WebhookEvent(type=kind, refund=refund, **base)
    return WebhookEvent(type="unknown", **base)
