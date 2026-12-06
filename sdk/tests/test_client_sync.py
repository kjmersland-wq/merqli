import asyncio
import inspect

import pytest

import merqli
from merqli import (
    CheckoutRequest,
    Client,
    Money,
    PriceCreate,
    ProductCreate,
    ProviderError,
    RateLimitedError,
    UnsupportedError,
    ValidationError,
    create_client,
    sync,
)
from merqli.testing import TestingProvider


def test_unavailable_and_unknown_adapters() -> None:
    for name in ("dodo", "stripe", "freemius", "paddle", "polar"):
        with pytest.raises(UnsupportedError):
            create_client(name)
    with pytest.raises(ValidationError):
        create_client("lemonsqueezy")
    with pytest.raises(ValidationError):
        create_client(TestingProvider(), seed=1)


def test_clients_are_independent() -> None:
    a, b = create_client("testing", seed=1), create_client("testing", seed=1)
    assert a.provider is not b.provider


def test_capability_gating_raises_unsupported() -> None:
    client = create_client(
        "testing", hosted_checkout=False, customer_portal=False, license_keys=False
    )

    async def go() -> None:
        with pytest.raises(UnsupportedError) as exc:
            await client.create_checkout(CheckoutRequest(price_id="p"))
        assert exc.value.feature == "hosted_checkout"
        with pytest.raises(UnsupportedError):
            await client.create_portal_session("c")
        with pytest.raises(UnsupportedError):
            await client.validate_license("k")

    asyncio.run(go())


class FlakyProvider(TestingProvider):
    def __init__(self, failures: list[Exception]) -> None:
        super().__init__()
        self.failures = failures
        self.calls = 0

    async def get_customer(self, customer_id: str):  # type: ignore[no-untyped-def]
        self.calls += 1
        if self.failures:
            raise self.failures.pop(0)
        return await super().get_customer(customer_id)

    async def create_product(self, request, *, idempotency_key=None):  # type: ignore[no-untyped-def]
        self.calls += 1
        raise ProviderError("boom", status_code=503)


def test_reads_retry_once_and_writes_never() -> None:
    sleeps: list[float] = []

    async def fake_sleep(s: float) -> None:
        sleeps.append(s)

    prov = FlakyProvider([RateLimitedError(retry_after=99)])
    cus = prov.seed_customer()
    client = Client(prov, sleep=fake_sleep)

    async def go() -> None:
        assert (await client.get_customer(cus.id)).id == cus.id
        assert prov.calls == 2 and sleeps == [5.0]  # retry delay is capped
        prov.failures = [ProviderError("a", status_code=500), ProviderError("b", status_code=500)]
        prov.calls = 0
        with pytest.raises(ProviderError):  # second failure propagates: at most one retry
            await client.get_customer(cus.id)
        assert prov.calls == 2
        prov.calls = 0
        with pytest.raises(ProviderError):
            await client.create_product(ProductCreate(name="x"))
        assert prov.calls == 1  # writes are not retried

    asyncio.run(go())


def test_validation_of_ids_and_urls() -> None:
    client = create_client("testing")

    async def go() -> None:
        with pytest.raises(ValidationError):
            await client.get_customer(" ")
        with pytest.raises(ValidationError):
            await client.register_webhook("http://example.com/x", ("order.paid",))
        ep = await client.register_webhook("http://localhost:8000/x", ("order.paid",))
        assert ep.secret is not None and ep.secret.get_secret_value() not in repr(ep)

    asyncio.run(go())


def test_async_context_manager_closes() -> None:
    async def go() -> TestingProvider:
        async with create_client("testing") as client:
            prov = client.provider
        assert isinstance(prov, TestingProvider)
        return prov

    assert asyncio.run(go()).closed


def test_sync_facade_has_the_same_public_api() -> None:
    def public(cls: type) -> dict[str, inspect.Signature]:
        return {
            n: inspect.signature(f)
            for n, f in inspect.getmembers(cls, inspect.isfunction)
            if not n.startswith("_")
        }

    a, s = public(Client), public(sync.SyncClient)
    a_methods = {n: sig for n, sig in a.items() if n not in {"aclose"}}
    for name, sig in a_methods.items():
        assert name in s, f"sync facade is missing {name}"
        assert list(sig.parameters) == list(s[name].parameters), name
        assert not inspect.iscoroutinefunction(getattr(sync.SyncClient, name))
    assert "close" in s


def test_sync_end_to_end_and_inside_running_loop() -> None:
    with sync.create_client("testing", seed=3) as client:
        product = client.create_product(ProductCreate(name="Pro"))
        price = client.create_price(
            PriceCreate(
                product_id=product.id, kind="one_time", amount=Money(amount=3900, currency="usd")
            )
        )
        assert client.create_checkout(CheckoutRequest(price_id=price.id)).price_id == price.id
        with pytest.raises(ValidationError):
            client.get_customer("")

        async def from_async_context() -> str:
            return client.create_product(ProductCreate(name="again")).name  # blocks, but works

        assert asyncio.run(from_async_context()) == "again"
    client.close()  # idempotent


def test_top_level_exports() -> None:
    assert merqli.create_client is create_client
    assert callable(merqli.verify_webhook)
