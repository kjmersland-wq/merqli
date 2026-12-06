import asyncio
from datetime import UTC, datetime

import pytest

from merqli import Money, NotFoundError, PriceCreate, ProductCreate, ValidationError
from merqli.testing import TestingProvider
from tests.provider_contract import ProviderContract

__test__ = True


class TestTestingProviderContract(ProviderContract):
    @pytest.fixture
    def provider(self) -> TestingProvider:
        return TestingProvider(seed=1)


def run(coro):  # type: ignore[no-untyped-def]
    return asyncio.run(coro)


def test_seed_makes_ids_deterministic() -> None:
    a = run(TestingProvider(seed=7).create_product(ProductCreate(name="A")))
    b = run(TestingProvider(seed=7).create_product(ProductCreate(name="A")))
    c = run(TestingProvider(seed=8).create_product(ProductCreate(name="A")))
    assert a.id == b.id != c.id


def test_clock_is_injectable() -> None:
    fixed = datetime(2030, 1, 1, tzinfo=UTC)
    p = TestingProvider(clock=lambda: fixed)
    cus = p.seed_customer("a@example.com")
    sub = p.seed_subscription(cus.id)
    assert cus.created_at == fixed and sub.current_period_start == fixed


def test_lists_page_two_at_a_time() -> None:
    p = TestingProvider()
    cus = p.seed_customer()
    ids = [p.seed_subscription(cus.id).id for _ in range(5)]

    async def collect() -> list[str]:
        out: list[str] = []
        cursor = None
        while True:
            page = await p.list_subscriptions(cursor=cursor)
            out += [s.id for s in page.items]
            cursor = page.next_cursor
            if cursor is None:
                return out

    assert run(collect()) == ids
    with pytest.raises(ValidationError):
        run(p.list_subscriptions(cursor="x"))


def test_cancel_flag_vs_immediate_and_terminal_status() -> None:
    p = TestingProvider()
    sub = p.seed_subscription(p.seed_customer().id)
    flagged = run(p.cancel_subscription(sub.id))
    assert flagged.cancel_at_period_end and flagged.status == "active"
    gone = run(p.cancel_subscription(sub.id, at_period_end=False))
    assert gone.status == "canceled"
    with pytest.raises(ValidationError):
        p.set_subscription_status(sub.id, "active")  # canceled is terminal


def test_licenses_validate_without_leaking() -> None:
    p = TestingProvider()
    ent = p.seed_entitlement(p.seed_customer().id, license_key="LIC-SECRET-1")
    from pydantic import SecretStr

    assert run(p.validate_license(SecretStr("LIC-SECRET-1"))).id == ent.id
    assert "LIC-SECRET-1" not in repr(ent)
    with pytest.raises(NotFoundError):
        run(p.validate_license(SecretStr("other")))


def test_price_needs_existing_product() -> None:
    p = TestingProvider()
    with pytest.raises(NotFoundError):
        run(
            p.create_price(
                PriceCreate(
                    product_id="ghost", kind="one_time", amount=Money(amount=1, currency="usd")
                )
            )
        )
