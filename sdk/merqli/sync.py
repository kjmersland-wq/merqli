"""Synchronous facade over the async :class:`~merqli.client.Client` (Django, Flask, scripts).

Usage: ``from merqli import sync; client = sync.create_client("stripe", ...)``.

Same method names and arguments as the async client. No logic is duplicated: every method hands the
async call to a private event loop running in a background thread and waits for the result, so it
also works inside a thread that already runs an event loop.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Coroutine
from types import TracebackType
from typing import Any, TypeVar

from pydantic import SecretStr

from merqli.client import Client
from merqli.client import create_client as _create_async_client
from merqli.providers import Provider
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

__all__ = ["SyncClient", "create_client"]

_T = TypeVar("_T")


class SyncClient:
    """Blocking client. Use as a context manager or call :meth:`close` when done."""

    def __init__(self, client: Client) -> None:
        self._client = client
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None

    def _ensure_loop(self) -> asyncio.AbstractEventLoop:
        with self._lock:
            if self._loop is None:
                loop = asyncio.new_event_loop()
                thread = threading.Thread(target=loop.run_forever, name="merqli-sync", daemon=True)
                thread.start()
                self._loop, self._thread = loop, thread
            return self._loop

    def _run(self, coro: Coroutine[Any, Any, _T]) -> _T:
        loop = self._ensure_loop()
        return asyncio.run_coroutine_threadsafe(coro, loop).result()

    @property
    def name(self) -> str:
        return self._client.name

    @property
    def capabilities(self) -> Any:
        return self._client.capabilities

    @property
    def provider(self) -> Provider:
        return self._client.provider

    def create_product(
        self, request: ProductCreate, *, idempotency_key: str | None = None
    ) -> Product:
        return self._run(self._client.create_product(request, idempotency_key=idempotency_key))

    def create_price(self, request: PriceCreate, *, idempotency_key: str | None = None) -> Price:
        return self._run(self._client.create_price(request, idempotency_key=idempotency_key))

    def create_checkout(
        self, request: CheckoutRequest, *, idempotency_key: str | None = None
    ) -> Checkout:
        return self._run(self._client.create_checkout(request, idempotency_key=idempotency_key))

    def create_portal_session(
        self, customer_id: str, *, return_url: str | None = None
    ) -> PortalSession:
        return self._run(self._client.create_portal_session(customer_id, return_url=return_url))

    def get_customer(self, customer_id: str) -> Customer:
        return self._run(self._client.get_customer(customer_id))

    def get_order(self, order_id: str) -> Order:
        return self._run(self._client.get_order(order_id))

    def get_subscription(self, subscription_id: str) -> Subscription:
        return self._run(self._client.get_subscription(subscription_id))

    def list_subscriptions(
        self, *, customer_id: str | None = None, cursor: str | None = None
    ) -> Page[Subscription]:
        return self._run(self._client.list_subscriptions(customer_id=customer_id, cursor=cursor))

    def get_entitlement(self, entitlement_id: str) -> Entitlement:
        return self._run(self._client.get_entitlement(entitlement_id))

    def list_entitlements(
        self, *, customer_id: str | None = None, cursor: str | None = None
    ) -> Page[Entitlement]:
        return self._run(self._client.list_entitlements(customer_id=customer_id, cursor=cursor))

    def validate_license(self, license_key: SecretStr | str) -> Entitlement:
        return self._run(self._client.validate_license(license_key))

    def cancel_subscription(
        self,
        subscription_id: str,
        *,
        at_period_end: bool = True,
        idempotency_key: str | None = None,
    ) -> Subscription:
        return self._run(
            self._client.cancel_subscription(
                subscription_id, at_period_end=at_period_end, idempotency_key=idempotency_key
            )
        )

    def register_webhook(
        self,
        url: str,
        events: tuple[EventType, ...],
        *,
        idempotency_key: str | None = None,
    ) -> WebhookEndpoint:
        return self._run(
            self._client.register_webhook(url, events, idempotency_key=idempotency_key)
        )

    def close(self) -> None:
        """Close the provider and stop the background loop. Safe to call twice."""
        with self._lock:
            loop, thread = self._loop, self._thread
            self._loop = self._thread = None
        if loop is None:
            return
        try:
            asyncio.run_coroutine_threadsafe(self._client.aclose(), loop).result()
        finally:
            loop.call_soon_threadsafe(loop.stop)
            if thread is not None:
                thread.join(timeout=5)
            loop.close()

    def __enter__(self) -> SyncClient:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()


def create_client(provider: str | Provider, **options: Any) -> SyncClient:
    """Like :func:`merqli.create_client` but returns a blocking :class:`SyncClient`."""
    return SyncClient(_create_async_client(provider, **options))
