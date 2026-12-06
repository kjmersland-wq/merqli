"""``create_client``: the one place that validates, gates capabilities and retries safe reads.

Adapters stay thin. The :class:`Client` wraps a :class:`~merqli.providers.Provider`:

* **Validation:** inputs are pydantic models; ids must be non-empty strings.
* **Capability gating:** unsupported calls raise :class:`~merqli.errors.UnsupportedError` before
  reaching the adapter.
* **Retries:** safe reads get at most one retry on a rate limit or a 5xx. Writes are never retried
  here (idempotency keys are the caller's tool for that).
* **No shared state:** every call to :func:`create_client` returns an independent client.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from types import TracebackType
from typing import Any, TypeVar

from pydantic import SecretStr

from merqli.errors import (
    MerqliError,
    ProviderError,
    RateLimitedError,
    UnsupportedError,
    ValidationError,
)
from merqli.providers import Provider, ensure_supported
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
    Subscription,
    WebhookEndpoint,
)

__all__ = ["MAX_RETRY_DELAY", "Client", "create_client"]

_T = TypeVar("_T")
MAX_RETRY_DELAY = 5.0
"""Upper bound (seconds) on how long the single read retry waits."""


def _retryable(exc: MerqliError) -> bool:
    if isinstance(exc, RateLimitedError):
        return True
    return isinstance(exc, ProviderError) and (exc.status_code or 0) >= 500


def _require_id(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{name} must be a non-empty string")
    return value


class Client:
    """Async client over one provider. Construct with :func:`create_client`."""

    def __init__(
        self,
        provider: Provider,
        *,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._provider = provider
        self._sleep = sleep

    @property
    def provider(self) -> Provider:
        return self._provider

    @property
    def name(self) -> str:
        return self._provider.name

    @property
    def capabilities(self) -> Any:
        return self._provider.capabilities

    async def _read(self, call: Callable[[], Awaitable[_T]]) -> _T:
        try:
            return await call()
        except MerqliError as exc:
            if not _retryable(exc):
                raise
            delay = (
                exc.retry_after if isinstance(exc, RateLimitedError) and exc.retry_after else 0.0
            )
            await self._sleep(min(max(delay, 0.0), MAX_RETRY_DELAY))
            return await call()

    # Catalogue ---------------------------------------------------------------------------
    async def create_product(
        self, request: ProductCreate, *, idempotency_key: str | None = None
    ) -> Product:
        return await self._provider.create_product(request, idempotency_key=idempotency_key)

    async def create_price(
        self, request: PriceCreate, *, idempotency_key: str | None = None
    ) -> Price:
        return await self._provider.create_price(request, idempotency_key=idempotency_key)

    # Checkout and portal -----------------------------------------------------------------
    async def create_checkout(
        self, request: CheckoutRequest, *, idempotency_key: str | None = None
    ) -> Checkout:
        ensure_supported(self._provider, "create_checkout")
        return await self._provider.create_checkout(request, idempotency_key=idempotency_key)

    async def create_portal_session(
        self, customer_id: str, *, return_url: str | None = None
    ) -> PortalSession:
        ensure_supported(self._provider, "create_portal_session")
        _require_id(customer_id, "customer_id")
        return await self._provider.create_portal_session(customer_id, return_url=return_url)

    # Reads (one bounded retry) -----------------------------------------------------------
    async def get_customer(self, customer_id: str) -> Customer:
        _require_id(customer_id, "customer_id")
        return await self._read(lambda: self._provider.get_customer(customer_id))

    async def get_order(self, order_id: str) -> Order:
        _require_id(order_id, "order_id")
        return await self._read(lambda: self._provider.get_order(order_id))

    async def get_subscription(self, subscription_id: str) -> Subscription:
        _require_id(subscription_id, "subscription_id")
        return await self._read(lambda: self._provider.get_subscription(subscription_id))

    async def list_subscriptions(
        self, *, customer_id: str | None = None, cursor: str | None = None
    ) -> Page[Subscription]:
        return await self._read(
            lambda: self._provider.list_subscriptions(customer_id=customer_id, cursor=cursor)
        )

    async def get_entitlement(self, entitlement_id: str) -> Entitlement:
        _require_id(entitlement_id, "entitlement_id")
        return await self._read(lambda: self._provider.get_entitlement(entitlement_id))

    async def list_entitlements(
        self, *, customer_id: str | None = None, cursor: str | None = None
    ) -> Page[Entitlement]:
        return await self._read(
            lambda: self._provider.list_entitlements(customer_id=customer_id, cursor=cursor)
        )

    async def validate_license(self, license_key: SecretStr | str) -> Entitlement:
        ensure_supported(self._provider, "validate_license")
        key = license_key if isinstance(license_key, SecretStr) else SecretStr(license_key)
        _require_id(key.get_secret_value(), "license_key")
        return await self._read(lambda: self._provider.validate_license(key))

    # Writes (never retried here) ---------------------------------------------------------
    async def cancel_subscription(
        self,
        subscription_id: str,
        *,
        at_period_end: bool = True,
        idempotency_key: str | None = None,
    ) -> Subscription:
        _require_id(subscription_id, "subscription_id")
        return await self._provider.cancel_subscription(
            subscription_id, at_period_end=at_period_end, idempotency_key=idempotency_key
        )

    async def register_webhook(
        self,
        url: str,
        events: tuple[EventType, ...],
        *,
        idempotency_key: str | None = None,
    ) -> WebhookEndpoint:
        if not url.startswith(("https://", "http://localhost", "http://127.0.0.1")):
            raise ValidationError("webhook url must be https (http only for localhost)")
        return await self._provider.register_webhook(url, events, idempotency_key=idempotency_key)

    async def aclose(self) -> None:
        await self._provider.aclose()

    async def __aenter__(self) -> Client:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.aclose()


def create_client(provider: str | Provider, **options: Any) -> Client:
    """Create a client for ``provider``: a name (``"testing"`` for now) or a Provider object.

    Real adapters arrive in Milestones 3-7; until then their names raise
    :class:`~merqli.errors.UnsupportedError`. Options go to the adapter constructor.
    """
    if not isinstance(provider, str):
        if options:
            raise ValidationError("options are only valid when creating a client by name")
        return Client(provider)
    if provider == "testing":
        from merqli.testing import TestingProvider

        return Client(TestingProvider(**options))
    if provider in {"dodo", "stripe", "freemius", "paddle", "polar"}:
        raise UnsupportedError(
            f"adapter:{provider}",
            provider=provider,
            message=f"the {provider} adapter is not available yet",
        )
    raise ValidationError(f"unknown provider {provider!r}")
