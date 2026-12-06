from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError as PydanticValidationError

from merqli import (
    EVENT_TYPES,
    AmountBreakdown,
    Checkout,
    Customer,
    Entitlement,
    License,
    Money,
    Order,
    Page,
    Price,
    PriceCreate,
    Product,
    Refund,
    Subscription,
    WebhookEndpoint,
    WebhookEvent,
    idempotency_key_for,
)
from merqli.types import MerqliModel

T0 = datetime(2026, 12, 6, 8, 0, tzinfo=UTC)


def usd(n: int) -> Money:
    return Money(amount=n, currency="usd")


def ids(**kw: Any) -> dict[str, Any]:
    return {"id": "x_1", "provider": "testing", **kw}


RAW = {"id": "x_1", "extra": {"deep": [1, {"a": None}]}, "n": 1.5}

CUSTOMER = Customer(**ids(email="a@b.c", name="A", created_at=T0, raw=RAW))
PRODUCT = Product(**ids(name="Pro", raw=RAW))
PRICE = Price(
    **ids(product_id="prod_1", kind="recurring", amount=usd(700), interval="month", raw=RAW)
)
CHECKOUT = Checkout(**ids(url="https://pay.example/c/1", price_id="p", expires_at=T0, raw=RAW))
SUBSCRIPTION = Subscription(
    **ids(customer_id="c", status="trialing", cancel_at_period_end=True, raw=RAW)
)
BREAKDOWN = AmountBreakdown(
    seller_of_record="provider",
    gross=usd(1000),
    tax_collected=usd(200),
    fee=usd(100),
    net=usd(700),
    payout=Money(amount=640, currency="eur"),
    fx_rate=Decimal("0.9143"),
)
ORDER = Order(**ids(status="paid", amounts=BREAKDOWN, created_at=T0, raw=RAW))
REFUND = Refund(**ids(amount=usd(100), initiated_by="provider", raw=RAW))
ENTITLEMENT = Entitlement(**ids(status="active", customer_id="c", activations_limit=3, raw=RAW))

PAYLOAD_FOR = {
    "checkout.completed": ("checkout", CHECKOUT),
    "order.paid": ("order", ORDER),
    "subscription.created": ("subscription", SUBSCRIPTION),
    "subscription.updated": ("subscription", SUBSCRIPTION),
    "subscription.canceled": ("subscription", SUBSCRIPTION),
    "license.issued": ("entitlement", ENTITLEMENT),
    "customer.updated": ("customer", CUSTOMER),
    "refund.created": ("refund", REFUND),
}


def event(type_: str) -> WebhookEvent:
    extra = {PAYLOAD_FOR[type_][0]: PAYLOAD_FOR[type_][1]} if type_ in PAYLOAD_FOR else {}
    return WebhookEvent(
        provider="testing",
        type=type_,  # type: ignore[arg-type]
        idempotency_key="testing:evt_1",
        occurred_at=T0,
        raw=RAW,
        **extra,
    )


ROUND_TRIP: list[MerqliModel] = [
    CUSTOMER,
    PRODUCT,
    PRICE,
    CHECKOUT,
    SUBSCRIPTION,
    BREAKDOWN,
    ORDER,
    REFUND,
    ENTITLEMENT,
    Page[Product](items=(PRODUCT,), next_cursor="c2"),
    *[event(t) for t in EVENT_TYPES],
]


@pytest.mark.parametrize("model", ROUND_TRIP, ids=lambda m: type(m).__name__)
def test_python_and_json_round_trip(model: MerqliModel) -> None:
    cls = type(model)
    assert cls.model_validate(model.model_dump()) == model
    assert cls.model_validate_json(model.model_dump_json()) == model


@pytest.mark.parametrize(
    "model", [CUSTOMER, PRODUCT, PRICE, CHECKOUT, SUBSCRIPTION, ORDER, REFUND, ENTITLEMENT]
)
def test_raw_payload_is_kept_untouched(model: Any) -> None:
    assert model.raw == RAW


# --- base rules: ids, datetimes, frozen, extra ----------------------------------------------


@pytest.mark.parametrize("bad", [1, "", None, 1.5])
def test_ids_must_be_non_empty_strings(bad: object) -> None:
    with pytest.raises(PydanticValidationError):
        Customer.model_validate({"id": bad, "provider": "testing"})


def test_unknown_provider_and_unknown_fields_are_rejected() -> None:
    with pytest.raises(PydanticValidationError):
        Customer.model_validate({"id": "1", "provider": "lemonsqueezy"})
    with pytest.raises(PydanticValidationError):
        Customer.model_validate({"id": "1", "provider": "stripe", "surprise": 1})


def test_models_are_frozen() -> None:
    with pytest.raises(PydanticValidationError):
        CUSTOMER.email = "x@y.z"  # type: ignore[misc]


def test_naive_datetimes_are_rejected_and_offsets_become_utc() -> None:
    with pytest.raises(PydanticValidationError):
        Customer(**ids(created_at=datetime(2026, 1, 1)))
    with pytest.raises(PydanticValidationError):
        Customer.model_validate({**ids(), "created_at": "2026-01-01T00:00:00"})
    oslo = timezone(timedelta(hours=1))
    c = Customer(**ids(created_at=datetime(2026, 1, 1, 12, 0, tzinfo=oslo)))
    assert c.created_at == datetime(2026, 1, 1, 11, 0, tzinfo=UTC)
    assert c.created_at is not None and c.created_at.utcoffset() == timedelta(0)


# --- amounts --------------------------------------------------------------------------------


def test_breakdown_payout_helpers() -> None:
    assert BREAKDOWN.payout_amount == 640 and BREAKDOWN.payout_currency == "eur"
    empty = AmountBreakdown(seller_of_record="merchant")
    assert empty.payout_amount is None and empty.payout_currency is None


def test_breakdown_parts_must_share_a_currency() -> None:
    with pytest.raises(PydanticValidationError):
        AmountBreakdown(
            seller_of_record="provider", gross=usd(1), fee=Money(amount=1, currency="eur")
        )


def test_fx_rate_needs_payout_and_is_never_a_float() -> None:
    with pytest.raises(PydanticValidationError):
        AmountBreakdown(seller_of_record="provider", fx_rate=Decimal("1.1"))
    for bad in (1.1, True, Decimal("0"), Decimal("-1")):
        with pytest.raises(PydanticValidationError):
            AmountBreakdown(seller_of_record="provider", payout=usd(1), fx_rate=bad)
    ok = AmountBreakdown(seller_of_record="provider", payout=usd(1), fx_rate="1.0823")  # type: ignore[arg-type]
    assert ok.fx_rate == Decimal("1.0823")


@pytest.mark.parametrize("bad", ["merchant_of_record", "processor", "", None])
def test_seller_of_record_values(bad: object) -> None:
    with pytest.raises(PydanticValidationError):
        AmountBreakdown(seller_of_record=bad)  # type: ignore[arg-type]


# --- prices ---------------------------------------------------------------------------------


def test_price_kind_and_interval_rules() -> None:
    PriceCreate(product_id="p", kind="one_time", amount=usd(3900))
    PriceCreate(product_id="p", kind="recurring", amount=usd(700), interval="month", trial_days=7)
    with pytest.raises(PydanticValidationError):
        PriceCreate(product_id="p", kind="recurring", amount=usd(700))
    with pytest.raises(PydanticValidationError):
        PriceCreate(product_id="p", kind="one_time", amount=usd(1), interval="month")
    with pytest.raises(PydanticValidationError):
        PriceCreate(product_id="p", kind="one_time", amount=usd(-1))
    with pytest.raises(PydanticValidationError):
        PriceCreate(product_id="p", kind="recurring", amount=usd(1), interval="decade")  # type: ignore[arg-type]
    with pytest.raises(PydanticValidationError):
        PriceCreate(
            product_id="p", kind="recurring", amount=usd(1), interval="month", interval_count=0
        )


# --- entitlements / licenses ----------------------------------------------------------------


def test_license_is_an_entitlement_alias() -> None:
    assert License is Entitlement


def test_license_key_never_reaches_json_repr_or_str() -> None:
    e = Entitlement(**ids(status="active", license_key="LIC-SECRET-123"))
    assert e.license_key is not None and e.license_key.get_secret_value() == "LIC-SECRET-123"
    assert "LIC-SECRET-123" not in e.model_dump_json()
    assert "LIC-SECRET-123" not in repr(e) and "LIC-SECRET-123" not in str(e)
    assert "LIC-SECRET-123" not in repr(e.model_dump())
    assert Entitlement.model_validate_json(e.model_dump_json()).license_key is None  # explicit loss
    assert Entitlement.model_validate(e.model_dump()) == e  # in-process copy keeps it


def test_entitlement_activation_invariants_and_expiry() -> None:
    with pytest.raises(PydanticValidationError):
        Entitlement(**ids(status="active", activations_limit=1, activations_used=2))
    with pytest.raises(PydanticValidationError):
        Entitlement(**ids(status="active", activations_used=-1))
    e = Entitlement(**ids(status="active", expires_at=T0))
    assert e.is_active_at(T0 - timedelta(seconds=1)) and not e.is_active_at(T0)
    assert not Entitlement(**ids(status="revoked")).is_active_at(T0)
    with pytest.raises(ValueError, match="timezone-aware"):
        e.is_active_at(datetime(2026, 1, 1))


def test_entitlement_source_defaults_to_provider_and_allows_merqli() -> None:
    assert ENTITLEMENT.source == "provider"
    assert Entitlement(**ids(status="active", source="merqli")).source == "merqli"
    with pytest.raises(PydanticValidationError):
        Entitlement(**ids(status="active", source="other"))


# --- webhook events -------------------------------------------------------------------------


def test_event_types_match_claude_md() -> None:
    assert EVENT_TYPES == (
        "checkout.completed",
        "order.paid",
        "subscription.created",
        "subscription.updated",
        "subscription.canceled",
        "license.issued",
        "customer.updated",
        "refund.created",
        "unknown",
    )


def test_unknown_event_needs_no_payload_and_keeps_raw() -> None:
    e = event("unknown")
    assert e.type == "unknown" and e.raw == RAW and e.subscription is None


@pytest.mark.parametrize("type_", sorted(PAYLOAD_FOR))
def test_each_known_event_requires_its_payload_and_nothing_else(type_: str) -> None:
    field, _ = PAYLOAD_FOR[type_]
    with pytest.raises(PydanticValidationError):
        WebhookEvent(provider="testing", type=type_, idempotency_key="k")  # type: ignore[arg-type]
    other = "customer" if field != "customer" else "refund"
    with pytest.raises(PydanticValidationError):
        WebhookEvent(
            provider="testing",
            type=type_,  # type: ignore[arg-type]
            idempotency_key="k",
            **{
                field: PAYLOAD_FOR[type_][1],
                other: PAYLOAD_FOR["customer.updated" if other == "customer" else "refund.created"][
                    1
                ],
            },
        )


def test_idempotency_key_is_always_required() -> None:
    for bad in ("", None):
        with pytest.raises(PydanticValidationError):
            WebhookEvent(provider="testing", type="unknown", idempotency_key=bad)  # type: ignore[arg-type]


def test_idempotency_key_construction() -> None:
    assert idempotency_key_for("stripe", event_id="evt_1") == "stripe:evt_1"
    body = b'{"a":1}'
    k = idempotency_key_for("freemius", raw_body=body)
    assert k == idempotency_key_for("freemius", raw_body=body) and k.startswith("freemius:sha256:")
    assert k != idempotency_key_for("freemius", raw_body=body + b" ")
    with pytest.raises(ValueError):
        idempotency_key_for("stripe")


def test_refund_initiator_is_optional_but_constrained() -> None:
    assert Refund(**ids(amount=usd(1))).initiated_by is None
    with pytest.raises(PydanticValidationError):
        Refund(**ids(amount=usd(1), initiated_by="customer"))


def test_webhook_endpoint_secret_never_serialized() -> None:
    ep = WebhookEndpoint(**ids(url="https://x.example/hook", secret="whsec_TOPSECRET"))
    assert "whsec_TOPSECRET" not in ep.model_dump_json()
    assert "whsec_TOPSECRET" not in repr(ep)
    assert ep.secret is not None and ep.secret.get_secret_value() == "whsec_TOPSECRET"
