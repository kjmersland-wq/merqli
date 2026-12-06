"""Reusable contract for any :class:`merqli.providers.Provider` (adapters reuse it in M3-M7).

Usage in an adapter's test module::

    class TestDodoContract(ProviderContract):
        @pytest.fixture
        def provider(self): return DodoProvider(..., transport=mock_transport)
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest

from merqli import (
    CheckoutRequest,
    Money,
    NotFoundError,
    PriceCreate,
    ProductCreate,
    Provider,
)


class ProviderContract:
    """Behaviour every provider must share. Subclasses supply a ``provider`` fixture."""

    @pytest.fixture
    def provider(self) -> AsyncIterator[Provider]:  # pragma: no cover - overridden
        raise NotImplementedError

    def run(self, coro):  # type: ignore[no-untyped-def]
        return asyncio.run(coro)

    def test_satisfies_protocol(self, provider: Provider) -> None:
        assert isinstance(provider, Provider)
        assert provider.capabilities.seller_of_record in ("provider", "merchant")

    def test_catalogue_and_checkout(self, provider: Provider) -> None:
        async def go() -> None:
            product = await provider.create_product(ProductCreate(name="Pro"))
            price = await provider.create_price(
                PriceCreate(
                    product_id=product.id,
                    kind="one_time",
                    amount=Money(amount=3900, currency="usd"),
                )
            )
            checkout = await provider.create_checkout(CheckoutRequest(price_id=price.id))
            assert checkout.price_id == price.id and checkout.url

        self.run(go())

    def test_missing_objects_raise_not_found(self, provider: Provider) -> None:
        async def go() -> None:
            with pytest.raises(NotFoundError):
                await provider.get_customer("nope")
            with pytest.raises(NotFoundError):
                await provider.get_subscription("nope")

        self.run(go())

    def test_idempotent_writes_return_the_same_object(self, provider: Provider) -> None:
        async def go() -> None:
            a = await provider.create_product(ProductCreate(name="X"), idempotency_key="k1")
            b = await provider.create_product(ProductCreate(name="X"), idempotency_key="k1")
            c = await provider.create_product(ProductCreate(name="X"), idempotency_key="k2")
            assert a.id == b.id != c.id

        self.run(go())

    def test_webhook_registration_does_not_duplicate(self, provider: Provider) -> None:
        async def go() -> None:
            url = "https://example.com/hooks"
            a = await provider.register_webhook(url, ("order.paid",))
            b = await provider.register_webhook(url, ("order.paid",))
            assert a.id == b.id
            assert "secret" not in repr(a)

        self.run(go())
