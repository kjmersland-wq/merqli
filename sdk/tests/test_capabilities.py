from typing import Any

import pytest
from pydantic import SecretStr
from pydantic import ValidationError as PydanticValidationError

from merqli import (
    FEATURES,
    REQUIRED_CAPABILITY,
    SELLER_OF_RECORD_BY_PROVIDER,
    Capabilities,
    CheckoutRequest,
    MerqliError,
    Provider,
    UnsupportedError,
    ensure_supported,
)


def test_seller_of_record_is_required() -> None:
    with pytest.raises(PydanticValidationError):
        Capabilities()  # type: ignore[call-arg]


@pytest.mark.parametrize("bad", ["merchant_of_record", "processor", "", None])
def test_seller_of_record_values_are_provider_or_merchant(bad: object) -> None:
    with pytest.raises(PydanticValidationError):
        Capabilities(seller_of_record=bad)  # type: ignore[arg-type]


def test_flags_default_to_false() -> None:
    caps = Capabilities(seller_of_record="merchant")
    assert all(not caps.supports(f) for f in FEATURES)
    assert not caps.is_merchant_of_record


def test_seller_of_record_by_provider_matches_claude_md() -> None:
    assert SELLER_OF_RECORD_BY_PROVIDER == {
        "dodo": "provider",
        "freemius": "provider",
        "paddle": "provider",
        "polar": "provider",
        "stripe": "merchant",
    }


def test_pause_behaviors_require_pause() -> None:
    with pytest.raises(PydanticValidationError):
        Capabilities(seller_of_record="merchant", pause_behaviors=("void",))
    ok = Capabilities(seller_of_record="merchant", pause=True, pause_behaviors=("void",))
    assert ok.pause_behaviors == ("void",)


@pytest.mark.parametrize("feature", FEATURES)
def test_require_raises_typed_error_naming_provider_and_feature(feature: str) -> None:
    caps = Capabilities(seller_of_record="provider")
    with pytest.raises(UnsupportedError) as info:
        caps.require(feature, provider="paddle")
    err = info.value
    assert isinstance(err, MerqliError)
    assert err.feature == feature and err.provider == "paddle"
    assert feature in str(err) and "paddle" in str(err)


@pytest.mark.parametrize("feature", FEATURES)
def test_require_passes_when_supported(feature: str) -> None:
    caps = Capabilities(seller_of_record="provider", **{feature: True})
    caps.require(feature)
    assert caps.supports(feature)


def test_unknown_feature_name_is_a_programming_error() -> None:
    with pytest.raises(ValueError, match="unknown feature"):
        Capabilities(seller_of_record="provider").supports("teleport")


class FakeProvider:
    """Implements every Provider method name; bodies are irrelevant for protocol checks."""

    def __init__(self, caps: Capabilities) -> None:
        self.name = "testing"
        self.capabilities = caps


def _stub(*_a: Any, **_k: Any) -> None:
    return None


PROVIDER_METHODS = [
    "create_product",
    "create_price",
    "create_checkout",
    "create_portal_session",
    "get_customer",
    "get_order",
    "get_subscription",
    "list_subscriptions",
    "cancel_subscription",
    "get_entitlement",
    "list_entitlements",
    "validate_license",
    "register_webhook",
    "aclose",
]

for _m in PROVIDER_METHODS:
    setattr(FakeProvider, _m, _stub)


def test_provider_protocol_is_runtime_checkable() -> None:
    assert isinstance(FakeProvider(Capabilities(seller_of_record="merchant")), Provider)
    assert not isinstance(object(), Provider)


def test_gated_methods_raise_instead_of_silently_dropping() -> None:
    bare = FakeProvider(Capabilities(seller_of_record="merchant"))
    for method, feature in REQUIRED_CAPABILITY.items():
        if feature:
            with pytest.raises(UnsupportedError) as info:
                ensure_supported(bare, method)  # type: ignore[arg-type]
            assert info.value.feature == feature
    ensure_supported(bare, "cancel_subscription")  # type: ignore[arg-type]  # ungated

    full = FakeProvider(
        Capabilities(
            seller_of_record="provider",
            hosted_checkout=True,
            customer_portal=True,
            license_keys=True,
        )
    )
    for method in REQUIRED_CAPABILITY:
        ensure_supported(full, method)  # type: ignore[arg-type]


def test_checkout_request_options_are_all_modelled() -> None:
    # Every option an adapter might drop must be an explicit field on the request.
    assert set(CheckoutRequest.model_fields) == {
        "price_id",
        "quantity",
        "customer_id",
        "customer_email",
        "success_url",
        "cancel_url",
        "metadata",
    }
    with pytest.raises(PydanticValidationError):
        CheckoutRequest.model_validate({"price_id": "p", "coupon": "FREE"})  # unknown option


def test_validate_license_takes_a_secret_not_a_plain_string() -> None:
    assert Provider.validate_license.__annotations__["license_key"] in ("SecretStr", SecretStr)
