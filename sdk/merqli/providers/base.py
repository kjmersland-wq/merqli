"""The interface every provider adapter implements (Milestones 3-7). Signatures only.

Design notes:

* Methods are ``async``; the CLI wraps them with ``asyncio.run``, the Worker awaits them directly.
* Write methods take ``idempotency_key``; writes are never retried without one.
* A provider is an object, never a global singleton. It holds no module-level mutable state.
* Capability-gated methods are listed in :data:`REQUIRED_CAPABILITY`; ``create_client`` (later)
  calls :func:`ensure_supported` before dispatching, so unsupported calls raise
  :class:`~merqli.errors.UnsupportedError` instead of being dropped.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from pydantic import SecretStr

from merqli.capabilities import Capabilities
from merqli.types import (
    Checkout,
    CheckoutRequest,
    Customer,
    Entitlement,
    EventType,
    Order,
    Page,
    PortalSession,
    Price,
    PriceCreate,
    Product,
    ProductCreate,
    ProviderName,
    Subscription,
    WebhookEndpoint,
)


@runtime_checkable
class Provider(Protocol):
    """Abstract provider. Adapters map provider objects to the normalized models in ``raw``-keeping
    form and map unknown states conservatively."""

    name: ProviderName
    capabilities: Capabilities

    # Catalogue
    async def create_product(
        self, request: ProductCreate, *, idempotency_key: str | None = None
    ) -> Product: ...

    async def create_price(
        self, request: PriceCreate, *, idempotency_key: str | None = None
    ) -> Price: ...

    # Checkout and portal
    async def create_checkout(
        self, request: CheckoutRequest, *, idempotency_key: str | None = None
    ) -> Checkout: ...

    async def create_portal_session(
        self, customer_id: str, *, return_url: str | None = None
    ) -> PortalSession: ...

    # Reads
    async def get_customer(self, customer_id: str) -> Customer: ...

    async def get_order(self, order_id: str) -> Order: ...

    async def get_subscription(self, subscription_id: str) -> Subscription: ...

    async def list_subscriptions(
        self, *, customer_id: str | None = None, cursor: str | None = None
    ) -> Page[Subscription]: ...

    # Subscription changes
    async def cancel_subscription(
        self,
        subscription_id: str,
        *,
        at_period_end: bool = True,
        idempotency_key: str | None = None,
    ) -> Subscription: ...

    # Entitlements / licenses
    async def get_entitlement(self, entitlement_id: str) -> Entitlement: ...

    async def list_entitlements(
        self, *, customer_id: str | None = None, cursor: str | None = None
    ) -> Page[Entitlement]: ...

    async def validate_license(self, license_key: SecretStr) -> Entitlement: ...

    # Webhooks
    async def register_webhook(
        self,
        url: str,
        events: tuple[EventType, ...],
        *,
        idempotency_key: str | None = None,
    ) -> WebhookEndpoint: ...

    async def aclose(self) -> None: ...


REQUIRED_CAPABILITY: dict[str, str] = {
    "create_checkout": "hosted_checkout",
    "create_portal_session": "customer_portal",
    "validate_license": "license_keys",
    "cancel_subscription": "",  # always available; listed so the table is exhaustive for writes
}
"""Provider method name -> capability flag it needs. Empty string means no gate."""


def ensure_supported(provider: Provider, method: str) -> None:
    """Raise :class:`~merqli.errors.UnsupportedError` if ``provider`` cannot run ``method``."""
    feature = REQUIRED_CAPABILITY.get(method, "")
    if feature:
        provider.capabilities.require(feature, provider=provider.name)
