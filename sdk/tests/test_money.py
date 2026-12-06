from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError as PydanticValidationError

from merqli import CurrencyMismatchError, Money, ValidationError, currency_exponent

CURRENCIES = st.sampled_from(["usd", "eur", "nok", "pln", "gbp", "jpy", "kwd"])
AMOUNTS = st.integers(min_value=-(10**12), max_value=10**12)
MONEY = st.builds(Money, amount=AMOUNTS, currency=CURRENCIES)


def usd(n: int) -> Money:
    return Money(amount=n, currency="usd")


# --- validation -----------------------------------------------------------------------------


@pytest.mark.parametrize("bad", [1.0, 12.5, True, "100", None, Decimal("1")])
def test_amount_must_be_a_real_int(bad: object) -> None:
    with pytest.raises(PydanticValidationError):
        Money(amount=bad, currency="usd")  # type: ignore[arg-type]


@pytest.mark.parametrize("bad", ["", "us", "usdd", "12a", "us$", 840, None])
def test_currency_must_be_three_letters(bad: object) -> None:
    with pytest.raises(PydanticValidationError):
        Money(amount=1, currency=bad)  # type: ignore[arg-type]


def test_currency_is_normalized_to_lowercase() -> None:
    assert Money(amount=1, currency="USD").currency == "usd"


def test_money_is_immutable() -> None:
    m = usd(5)
    with pytest.raises(PydanticValidationError):
        m.amount = 6  # type: ignore[misc]


@given(MONEY)
def test_json_and_python_round_trip(m: Money) -> None:
    assert Money.model_validate_json(m.model_dump_json()) == m
    assert Money.model_validate(m.model_dump()) == m


def test_json_float_amount_is_rejected() -> None:
    with pytest.raises(PydanticValidationError):
        Money.model_validate_json('{"amount": 10.5, "currency": "usd"}')


# --- arithmetic -----------------------------------------------------------------------------


@given(AMOUNTS, AMOUNTS, AMOUNTS, CURRENCIES)
def test_addition_is_commutative_associative_with_inverse(a: int, b: int, c: int, cur: str) -> None:
    x, y, z = (Money(amount=n, currency=cur) for n in (a, b, c))
    assert x + y == y + x
    assert (x + y) + z == x + (y + z)
    assert (x + y) - y == x
    assert x + (-x) == Money.zero(cur)
    assert abs(x).amount == abs(a)


@given(AMOUNTS, st.integers(min_value=-1000, max_value=1000), CURRENCIES)
def test_integer_multiplication(a: int, k: int, cur: str) -> None:
    assert (Money(amount=a, currency=cur) * k).amount == a * k
    assert (k * Money(amount=a, currency=cur)).amount == a * k


@pytest.mark.parametrize("bad", [1.5, True, "2", Decimal("2")])
def test_multiplication_only_by_int(bad: object) -> None:
    with pytest.raises(TypeError):
        usd(1) * bad  # type: ignore[operator]


@given(MONEY, MONEY)
def test_mixing_currencies_always_raises(a: Money, b: Money) -> None:
    if a.currency == b.currency:
        assert (a + b).amount == a.amount + b.amount
        assert (a < b) == (a.amount < b.amount)
    else:
        for op in (
            lambda: a + b,
            lambda: a - b,
            lambda: a < b,
            lambda: a <= b,
            lambda: a > b,
            lambda: a >= b,
        ):
            with pytest.raises(CurrencyMismatchError):
                op()


def test_adding_a_plain_number_is_a_type_error() -> None:
    with pytest.raises(TypeError):
        usd(1) + 1  # type: ignore[operator]


def test_sum_enforces_currency_and_handles_empty() -> None:
    assert Money.sum([], currency="eur") == Money.zero("eur")
    assert Money.sum([usd(1), usd(2)], currency="usd") == usd(3)
    with pytest.raises(CurrencyMismatchError):
        Money.sum([usd(1)], currency="eur")


# --- scale and allocate ---------------------------------------------------------------------


def test_scale_uses_bankers_rounding_and_rejects_float() -> None:
    assert usd(1999).scale("0.05") == usd(100)  # 99.95 -> 100
    assert usd(5).scale("0.5") == usd(2)  # 2.5 -> 2 (half to even)
    assert usd(7).scale("0.5") == usd(4)  # 3.5 -> 4
    with pytest.raises(TypeError):
        usd(5).scale(0.5)  # type: ignore[arg-type]


@given(
    AMOUNTS, st.lists(st.integers(min_value=0, max_value=50), min_size=1, max_size=8), CURRENCIES
)
def test_allocate_never_loses_or_invents_a_minor_unit(
    amount: int, ratios: list[int], cur: str
) -> None:
    m = Money(amount=amount, currency=cur)
    if sum(ratios) == 0:
        with pytest.raises(ValidationError):
            m.allocate(ratios)
        return
    parts = m.allocate(ratios)
    assert len(parts) == len(ratios)
    assert Money.sum(parts, currency=cur) == m
    total = sum(ratios)
    for part, r in zip(parts, ratios, strict=True):
        exact = Decimal(amount) * r / total
        assert abs(Decimal(part.amount) - exact) < 1
        if r == 0:
            assert part.amount == 0


@pytest.mark.parametrize("bad", [[], [-1, 2], [True], [1.5]])
def test_allocate_rejects_bad_ratios(bad: list[object]) -> None:
    with pytest.raises(ValidationError):
        usd(10).allocate(bad)  # type: ignore[arg-type]


# --- major units and formatting -------------------------------------------------------------


@given(MONEY)
def test_major_unit_round_trip(m: Money) -> None:
    assert Money.from_major(m.to_major(), m.currency) == m


def test_from_major_examples_and_rejections() -> None:
    assert Money.from_major("12.34", "usd") == usd(1234)
    assert Money.from_major(5, "jpy").amount == 5
    assert Money.from_major("1.234", "kwd").amount == 1234
    with pytest.raises(ValidationError):
        Money.from_major("12.345", "usd")  # never round silently
    with pytest.raises(ValidationError):
        Money.from_major("1.5", "jpy")
    with pytest.raises(ValidationError):
        Money.from_major("abc", "usd")
    with pytest.raises(TypeError):
        Money.from_major(12.34, "usd")  # type: ignore[arg-type]


def test_exponents() -> None:
    assert (currency_exponent("usd"), currency_exponent("jpy"), currency_exponent("kwd")) == (
        2,
        0,
        3,
    )


def test_formatting_keeps_the_currency_code_and_respects_locale() -> None:
    assert usd(123456).format() == "1,234.56 USD"
    assert usd(123456).format("nb") == "1\u00a0234,56 USD"  # nb is an alias of no
    assert usd(123456).format("no") == "1\u00a0234,56 USD"
    assert usd(123456).format("pl") == "1\u00a0234,56 USD"
    assert usd(123456).format("sv") == "1\u00a0234,56 USD"
    assert usd(123456).format("de") == "1.234,56 USD"
    assert usd(123456).format("nb-NO", with_code=False) == "1\u00a0234,56"
    assert Money(amount=-5, currency="nok").format() == "-0.05 NOK"
    assert Money(amount=1500, currency="jpy").format() == "1,500 JPY"
    assert Money(amount=1234, currency="kwd").format() == "1.234 KWD"
    assert str(usd(100)) == "1.00 USD"
    with pytest.raises(ValidationError):
        usd(1).format("xx")


@given(MONEY)
def test_format_never_raises_and_always_has_code(m: Money) -> None:
    for loc in ("en", "nb", "no", "pl", "sv", "de"):
        assert m.format(loc).endswith(m.currency.upper())
