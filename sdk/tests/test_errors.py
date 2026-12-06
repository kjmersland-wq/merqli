import pytest

from merqli import (
    AuthError,
    CurrencyMismatchError,
    MerqliError,
    NotFoundError,
    ProviderError,
    RateLimitedError,
    UnsupportedError,
    ValidationError,
)

SECRET = "sk_live_SUPER_SECRET"


@pytest.mark.parametrize(
    "cls", [AuthError, NotFoundError, RateLimitedError, ValidationError, ProviderError]
)
def test_all_errors_share_a_base_and_carry_provider_and_raw(cls: type[MerqliError]) -> None:
    raw = {"error": {"message": "nope"}}
    err = cls("boom", provider="stripe", raw=raw)
    assert isinstance(err, MerqliError) and isinstance(err, Exception)
    assert err.provider == "stripe" and err.raw is raw and err.message == "boom"
    assert str(err) == "[stripe] boom"


def test_raw_never_appears_in_str_or_repr() -> None:
    err = ProviderError("bad response", provider="dodo", raw={"api_key": SECRET}, status_code=500)
    assert SECRET not in str(err) and SECRET not in repr(err)
    assert err.raw == {"api_key": SECRET}  # still available to code that needs it
    assert "500" in repr(err)


def test_rate_limited_has_retry_after_and_429() -> None:
    err = RateLimitedError(retry_after=2.5, provider="paddle")
    assert err.retry_after == 2.5 and err.status_code == 429


def test_unsupported_names_feature() -> None:
    err = UnsupportedError("license_keys", provider="stripe")
    assert err.feature == "license_keys"
    assert "stripe does not support license_keys" in str(err)
    assert "this provider" in str(UnsupportedError("pause"))


def test_currency_mismatch_is_a_validation_error() -> None:
    assert issubclass(CurrencyMismatchError, ValidationError)


def test_no_provider_prints_plainly() -> None:
    assert str(ValidationError("bad input")) == "bad input"
