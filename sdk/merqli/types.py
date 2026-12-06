"""Normalized, immutable models shared by every provider adapter.

Rules (see CLAUDE.md): money is integer minor units; IDs are ``str``; datetimes are timezone-aware
UTC; every model that maps a provider object keeps the untouched payload in ``raw``. Secrets
(license keys, webhook secrets) are ``SecretStr`` and are never written to JSON.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Any, Generic, Literal, TypeVar, get_args

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    SecretStr,
    StringConstraints,
    field_serializer,
    model_validator,
)

from merqli.money import Money

# --------------------------------------------------------------------------------------------
# Scalars
# --------------------------------------------------------------------------------------------

ProviderName = Literal["dodo", "stripe", "freemius", "paddle", "polar", "testing"]
SellerOfRecord = Literal["provider", "merchant"]
"""Who legally sells to the customer. Read it as "who is the seller?":

* ``"provider"``: the provider is the Merchant of Record (MoR). It sells to the customer, collects
  and remits sales tax/VAT, and pays you out. Dodo, Freemius, Paddle and Polar.
* ``"merchant"``: you sell. The provider is only the payment processor, so you are responsible
  for VAT/OSS and invoicing. Stripe.

It is a fixed fact of each provider (see ``SELLER_OF_RECORD_BY_PROVIDER``) and drives what tax
fields mean: provider-collected tax for ``"provider"``, tax only when a tax API is used for
``"merchant"``."""

SubscriptionStatus = Literal[
    "incomplete", "trialing", "active", "past_due", "unpaid", "paused", "canceled"
]
SUBSCRIPTION_STATUSES: tuple[str, ...] = get_args(SubscriptionStatus)

EventType = Literal[
    "checkout.completed",
    "order.paid",
    "subscription.created",
    "subscription.updated",
    "subscription.canceled",
    "license.issued",
    "customer.updated",
    "refund.created",
    "unknown",
]
EVENT_TYPES: tuple[str, ...] = get_args(EventType)

Id = Annotated[str, StringConstraints(strict=True, min_length=1)]


def _to_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("datetime must be timezone-aware")
    return value.astimezone(UTC)


UtcDatetime = Annotated[datetime, AfterValidator(_to_utc)]
"""Timezone-aware datetime, normalized to UTC. Naive datetimes are rejected."""


def _reject_float(value: object) -> object:
    if isinstance(value, bool | float):
        raise ValueError("must be a Decimal, int or str, never float")
    return value


FxRate = Annotated[Decimal, BeforeValidator(_reject_float), Field(gt=0)]
"""Exchange rate. ``Decimal`` only (the one place Decimal is allowed); never a float."""


# --------------------------------------------------------------------------------------------
# Base classes
# --------------------------------------------------------------------------------------------


class MerqliModel(BaseModel):
    """Frozen base: no mutation, no unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class ProviderObject(MerqliModel):
    """A model that maps an object at a provider; keeps the untouched payload in ``raw``."""

    id: Id
    provider: ProviderName
    raw: dict[str, Any] = Field(default_factory=dict, repr=False)


T = TypeVar("T")


class Page(MerqliModel, Generic[T]):
    """One page of a list result. ``next_cursor`` is ``None`` on the last page."""

    items: tuple[T, ...]
    next_cursor: str | None = None


# --------------------------------------------------------------------------------------------
# Amounts
# --------------------------------------------------------------------------------------------


class AmountBreakdown(MerqliModel):
    """Who got what on a money-moving object. All parts are optional (providers differ).

    ``gross``, ``tax_collected``, ``fee`` and ``net`` share one currency. ``payout`` is in the
    currency the provider pays out in; ``fx_rate`` is the rate applied to get there. We do not
    enforce ``net == gross - tax - fee`` because providers differ (e.g. whether tax sits inside
    ``gross``); adapters document their mapping.

    Tax semantics: for ``seller_of_record="provider"`` ``tax_collected`` is tax the provider
    collected and remits. For ``"merchant"`` it is filled only when a tax API was actually used.
    """

    seller_of_record: SellerOfRecord
    gross: Money | None = None
    tax_collected: Money | None = None
    fee: Money | None = None
    net: Money | None = None
    payout: Money | None = None
    fx_rate: FxRate | None = None

    @model_validator(mode="after")
    def _consistent(self) -> AmountBreakdown:
        currencies = {m.currency for m in (self.gross, self.tax_collected, self.fee, self.net) if m}
        if len(currencies) > 1:
            raise ValueError(f"gross/tax/fee/net must share one currency, got {sorted(currencies)}")
        if self.fx_rate is not None and self.payout is None:
            raise ValueError("fx_rate requires payout")
        return self

    @property
    def payout_amount(self) -> int | None:
        """Payout in minor units, or ``None``."""
        return self.payout.amount if self.payout else None

    @property
    def payout_currency(self) -> str | None:
        """Payout currency, or ``None``."""
        return self.payout.currency if self.payout else None


# --------------------------------------------------------------------------------------------
# Catalogue
# --------------------------------------------------------------------------------------------


class Customer(ProviderObject):
    email: str | None = None
    name: str | None = None
    created_at: UtcDatetime | None = None
    metadata: dict[str, str] = Field(default_factory=dict)


class ProductCreate(MerqliModel):
    """Request to create a product."""

    name: Annotated[str, StringConstraints(strict=True, min_length=1)]
    description: str | None = None
    metadata: dict[str, str] = Field(default_factory=dict)


class Product(ProviderObject):
    name: str
    description: str | None = None
    active: bool = True
    metadata: dict[str, str] = Field(default_factory=dict)


Interval = Literal["day", "week", "month", "year"]


class PriceSpec(MerqliModel):
    """What a price is. ``kind="recurring"`` requires ``interval``; ``"one_time"`` forbids it."""

    product_id: Id
    kind: Literal["one_time", "recurring"]
    amount: Money
    interval: Interval | None = None
    interval_count: Annotated[int, Field(ge=1, strict=True)] = 1
    trial_days: Annotated[int, Field(ge=0, strict=True)] | None = None

    @model_validator(mode="after")
    def _kind_matches_interval(self) -> PriceSpec:
        if self.kind == "recurring" and self.interval is None:
            raise ValueError("recurring price requires an interval")
        if self.kind == "one_time" and (self.interval is not None or self.trial_days is not None):
            raise ValueError("one_time price cannot have interval or trial_days")
        if self.amount.is_negative:
            raise ValueError("price amount cannot be negative")
        return self


class PriceCreate(PriceSpec):
    """Request to create a price."""


class Price(ProviderObject, PriceSpec):
    active: bool = True
    metadata: dict[str, str] = Field(default_factory=dict)


# --------------------------------------------------------------------------------------------
# Checkout and portal
# --------------------------------------------------------------------------------------------


class CheckoutRequest(MerqliModel):
    """Request for a checkout. Every option set must be honoured or raise ``UnsupportedError``."""

    price_id: Id
    quantity: Annotated[int, Field(ge=1, strict=True)] = 1
    customer_id: str | None = None
    customer_email: str | None = None
    success_url: str | None = None
    cancel_url: str | None = None
    metadata: dict[str, str] = Field(default_factory=dict)


class Checkout(ProviderObject):
    url: str | None = None
    status: Literal["open", "complete", "expired"] = "open"
    price_id: str | None = None
    customer_id: str | None = None
    expires_at: UtcDatetime | None = None
    metadata: dict[str, str] = Field(default_factory=dict)


class PortalSession(MerqliModel):
    """A short-lived link to the provider's customer portal."""

    url: str
    customer_id: Id
    expires_at: UtcDatetime | None = None
    raw: dict[str, Any] = Field(default_factory=dict, repr=False)


# --------------------------------------------------------------------------------------------
# Subscriptions
# --------------------------------------------------------------------------------------------


def can_transition(old: SubscriptionStatus, new: SubscriptionStatus) -> bool:
    """``canceled`` is terminal: nothing leaves it. Every other move is allowed."""
    return new == "canceled" if old == "canceled" else True


class Subscription(ProviderObject):
    """A recurring relationship.

    ``cancel_at_period_end`` and ``pause_at_period_end`` are flags, not statuses. ``status ==
    "canceled"`` always means the subscription has ended and cannot come back; ``paused`` means a
    pause is already in effect.
    """

    customer_id: Id
    price_id: str | None = None
    status: SubscriptionStatus
    cancel_at_period_end: bool = False
    pause_at_period_end: bool = False
    quantity: Annotated[int, Field(ge=1, strict=True)] = 1
    amount: Money | None = None
    current_period_start: UtcDatetime | None = None
    current_period_end: UtcDatetime | None = None
    trial_end: UtcDatetime | None = None
    canceled_at: UtcDatetime | None = None
    ended_at: UtcDatetime | None = None
    metadata: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _invariants(self) -> Subscription:
        if self.status == "canceled" and (self.cancel_at_period_end or self.pause_at_period_end):
            raise ValueError("a canceled subscription has no pending cancel/pause flags")
        if self.status == "paused" and self.pause_at_period_end:
            raise ValueError("pause_at_period_end must be False once status is paused")
        start, end = self.current_period_start, self.current_period_end
        if start and end and end < start:
            raise ValueError("current_period_end is before current_period_start")
        return self

    @property
    def is_terminal(self) -> bool:
        """True only for ``canceled``."""
        return self.status == "canceled"


# --------------------------------------------------------------------------------------------
# Orders
# --------------------------------------------------------------------------------------------


class Order(ProviderObject):
    """A completed or attempted payment."""

    status: Literal["pending", "paid", "failed", "refunded", "partially_refunded"]
    amounts: AmountBreakdown
    customer_id: str | None = None
    subscription_id: str | None = None
    price_id: str | None = None
    invoice_url: str | None = None
    created_at: UtcDatetime | None = None


class Refund(ProviderObject):
    amount: Money
    order_id: str | None = None
    initiated_by: Literal["provider", "merchant"] | None = None
    reason: str | None = None
    created_at: UtcDatetime | None = None


# --------------------------------------------------------------------------------------------
# Entitlements / licenses (first-class)
# --------------------------------------------------------------------------------------------


class Entitlement(ProviderObject):
    """The right to use something. Also the license object (:data:`License` is an alias).

    ``source="provider"`` when the provider issues and validates it (Freemius, Dodo, Polar);
    ``source="merqli"`` when the provider has no native licenses (Stripe, Paddle) and Merqli
    stores the entitlement itself. ``license_key`` is a ``SecretStr`` and is never serialized to
    JSON, so it cannot leak through logs or API responses.
    """

    status: Literal["active", "inactive", "expired", "revoked"]
    source: Literal["provider", "merqli"] = "provider"
    customer_id: str | None = None
    product_id: str | None = None
    subscription_id: str | None = None
    license_key: SecretStr | None = Field(default=None, repr=False)
    activations_limit: Annotated[int, Field(ge=0, strict=True)] | None = None
    activations_used: Annotated[int, Field(ge=0, strict=True)] = 0
    expires_at: UtcDatetime | None = None
    metadata: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _activations(self) -> Entitlement:
        if self.activations_limit is not None and self.activations_used > self.activations_limit:
            raise ValueError("activations_used exceeds activations_limit")
        return self

    @field_serializer("license_key", when_used="json")
    def _never_serialize_key(self, value: SecretStr | None) -> None:
        return None

    def is_active_at(self, moment: datetime) -> bool:
        """Active status and not past ``expires_at`` at ``moment`` (must be timezone-aware)."""
        at = _to_utc(moment)
        return self.status == "active" and (self.expires_at is None or at < self.expires_at)


License = Entitlement
"""Alias: a license is an entitlement."""


# --------------------------------------------------------------------------------------------
# Webhooks
# --------------------------------------------------------------------------------------------


class WebhookEndpoint(ProviderObject):
    """A webhook endpoint registered at a provider. ``secret`` is never serialized to JSON."""

    url: str
    events: tuple[EventType, ...] = ()
    enabled: bool = True
    secret: SecretStr | None = Field(default=None, repr=False)

    @field_serializer("secret", when_used="json")
    def _never_serialize_secret(self, value: SecretStr | None) -> None:
        return None


def idempotency_key_for(
    provider: str, *, event_id: str | None = None, raw_body: bytes | None = None
) -> str:
    """``provider:event_id`` if the provider sends an id, else ``provider:sha256:<body hash>``."""
    if event_id:
        return f"{provider}:{event_id}"
    if raw_body is None:
        raise ValueError("need event_id or raw_body to build an idempotency key")
    return f"{provider}:sha256:{hashlib.sha256(raw_body).hexdigest()}"


# Which payload field each event type must carry. ``unknown`` carries none.
_PAYLOAD_FOR_EVENT: dict[str, str] = {
    "checkout.completed": "checkout",
    "order.paid": "order",
    "subscription.created": "subscription",
    "subscription.updated": "subscription",
    "subscription.canceled": "subscription",
    "license.issued": "entitlement",
    "customer.updated": "customer",
    "refund.created": "refund",
}


class WebhookEvent(MerqliModel):
    """A verified, normalized webhook event.

    ``idempotency_key`` is always set. ``raw`` is the untouched parsed provider payload. Event
    types the provider sends that we do not map parse as ``type="unknown"`` (never an error).
    Each known type must carry its matching payload (e.g. ``subscription.*`` -> ``subscription``).
    """

    provider: ProviderName
    type: EventType
    idempotency_key: Id
    id: str | None = None
    occurred_at: UtcDatetime | None = None
    checkout: Checkout | None = None
    order: Order | None = None
    subscription: Subscription | None = None
    entitlement: Entitlement | None = None
    customer: Customer | None = None
    refund: Refund | None = None
    raw: dict[str, Any] = Field(default_factory=dict, repr=False)

    @model_validator(mode="after")
    def _payload_matches_type(self) -> WebhookEvent:
        required = _PAYLOAD_FOR_EVENT.get(self.type)
        for name in ("checkout", "order", "subscription", "entitlement", "customer", "refund"):
            present = getattr(self, name) is not None
            if name == required and not present:
                raise ValueError(f"{self.type} requires {name}")
            if name != required and present:
                raise ValueError(f"{self.type} must not carry {name}")
        return self
