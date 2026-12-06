"""Money as integer minor units plus a lowercase ISO 4217 currency code. Never floats."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from typing import Self

from pydantic import BaseModel, ConfigDict, StrictInt, StrictStr, field_validator

from merqli.errors import CurrencyMismatchError, ValidationError

_CURRENCY_RE = re.compile(r"^[a-z]{3}$")

# ISO 4217 minor-unit exponents that differ from the default of 2.
# Provider quirks (e.g. Stripe"s special handling of ISK/UGX) belong in the adapters.
_ZERO_DECIMAL = frozenset(
    [
        "bif",
        "clp",
        "djf",
        "gnf",
        "isk",
        "jpy",
        "kmf",
        "krw",
        "pyg",
        "rwf",
        "ugx",
        "uyi",
        "vnd",
        "vuv",
        "xaf",
        "xof",
        "xpf",
    ]
)
_THREE_DECIMAL = frozenset(["bhd", "iqd", "jod", "kwd", "lyd", "omr", "tnd"])

# (thousands separator, decimal separator). `nb` is an alias of `no`.
_SEPARATORS: dict[str, tuple[str, str]] = {
    "en": (",", "."),
    "nb": ("\u00a0", ","),
    "no": ("\u00a0", ","),
    "pl": ("\u00a0", ","),
    "sv": ("\u00a0", ","),
    "de": (".", ","),
}


def normalize_currency(value: str) -> str:
    """Lowercase and validate a three-letter currency code."""
    code = value.strip().lower()
    if not _CURRENCY_RE.match(code):
        raise ValueError(f"currency must be a 3-letter ISO 4217 code, got {value!r}")
    return code


def currency_exponent(currency: str) -> int:
    """Number of minor-unit digits for ``currency`` (2 for usd, 0 for jpy, 3 for kwd)."""
    code = normalize_currency(currency)
    if code in _ZERO_DECIMAL:
        return 0
    if code in _THREE_DECIMAL:
        return 3
    return 2


class Money(BaseModel):
    """An amount in integer minor units (e.g. cents) in one currency. Immutable.

    ``amount`` must be an ``int`` (floats and bools are rejected). ``currency`` is stored
    lowercase. Arithmetic between different currencies raises
    :class:`~merqli.errors.CurrencyMismatchError`. Negative amounts are allowed (refunds).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    amount: StrictInt
    currency: StrictStr

    @field_validator("currency")
    @classmethod
    def _currency(cls, v: str) -> str:
        return normalize_currency(v)

    # -- construction -------------------------------------------------------------------------

    @classmethod
    def zero(cls, currency: str) -> Self:
        """A zero amount in ``currency``."""
        return cls(amount=0, currency=currency)

    @classmethod
    def from_major(cls, value: Decimal | int | str, currency: str) -> Self:
        """Build from a major-unit value such as ``"12.34"``. Floats are rejected.

        Raises :class:`~merqli.errors.ValidationError` if the value has more decimal places than
        the currency allows (we never round silently).
        """
        if isinstance(value, bool | float):
            raise TypeError("pass major units as Decimal, int or str, never float")
        try:
            dec = Decimal(value)
        except InvalidOperation as exc:
            raise ValidationError(f"not a decimal number: {value!r}") from exc
        exp = currency_exponent(currency)
        minor = dec.scaleb(exp)
        if minor != minor.to_integral_value() or not minor.is_finite():
            raise ValidationError(f"{value!r} has more than {exp} decimal places for {currency}")
        return cls(amount=int(minor), currency=currency)

    @classmethod
    def sum(cls, items: Iterable[Money], *, currency: str) -> Self:
        """Sum ``items``; ``currency`` fixes the result for empty input and is enforced."""
        total = Money.zero(currency)
        for item in items:
            total = total + item
        return cls(amount=total.amount, currency=total.currency)

    # -- inspection ---------------------------------------------------------------------------

    @property
    def exponent(self) -> int:
        """Minor-unit digits for this currency."""
        return currency_exponent(self.currency)

    def to_major(self) -> Decimal:
        """The amount in major units as an exact ``Decimal``."""
        return Decimal(self.amount).scaleb(-self.exponent)

    @property
    def is_zero(self) -> bool:
        return self.amount == 0

    @property
    def is_negative(self) -> bool:
        return self.amount < 0

    def format(self, locale: str = "en", *, with_code: bool = True) -> str:
        """Human-readable string, e.g. ``"1,234.50 USD"`` (en) or ``"1 234,50 USD"`` (nb).

        The currency code is kept explicit by default: provider amounts are never silently
        converted or shown without their currency.
        """
        lang = locale.replace("_", "-").split("-")[0].lower()
        if lang not in _SEPARATORS:
            raise ValidationError(f"unsupported locale for formatting: {locale!r}")
        group, dec_sep = _SEPARATORS[lang]
        exp = self.exponent
        major = Decimal(abs(self.amount)).scaleb(-exp)
        whole, _, frac = f"{major:.{exp}f}".partition(".")
        text = f"{int(whole):,}".replace(",", group)
        if exp:
            text += dec_sep + frac
        if self.amount < 0:
            text = "-" + text
        return f"{text} {self.currency.upper()}" if with_code else text

    # -- arithmetic ---------------------------------------------------------------------------

    def _same(self, other: Money) -> None:
        if self.currency != other.currency:
            raise CurrencyMismatchError(
                f"cannot combine {self.currency} with {other.currency}; convert explicitly"
            )

    def __add__(self, other: object) -> Money:
        if not isinstance(other, Money):
            return NotImplemented
        self._same(other)
        return Money(amount=self.amount + other.amount, currency=self.currency)

    def __sub__(self, other: object) -> Money:
        if not isinstance(other, Money):
            return NotImplemented
        self._same(other)
        return Money(amount=self.amount - other.amount, currency=self.currency)

    def __neg__(self) -> Money:
        return Money(amount=-self.amount, currency=self.currency)

    def __abs__(self) -> Money:
        return Money(amount=abs(self.amount), currency=self.currency)

    def __mul__(self, other: object) -> Money:
        if isinstance(other, bool) or not isinstance(other, int):
            return NotImplemented
        return Money(amount=self.amount * other, currency=self.currency)

    __rmul__ = __mul__

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, Money):
            return NotImplemented
        self._same(other)
        return self.amount < other.amount

    def __le__(self, other: object) -> bool:
        if not isinstance(other, Money):
            return NotImplemented
        self._same(other)
        return self.amount <= other.amount

    def __gt__(self, other: object) -> bool:
        if not isinstance(other, Money):
            return NotImplemented
        self._same(other)
        return self.amount > other.amount

    def __ge__(self, other: object) -> bool:
        if not isinstance(other, Money):
            return NotImplemented
        self._same(other)
        return self.amount >= other.amount

    def scale(self, factor: Decimal | int | str, rounding: str = ROUND_HALF_EVEN) -> Money:
        """Multiply by an exact rational ``factor`` (e.g. ``"0.05"`` for 5%), rounding to a
        whole minor unit with ``rounding`` (banker"s rounding by default). Floats are rejected."""
        if isinstance(factor, bool | float):
            raise TypeError("scale factor must be Decimal, int or str, never float")
        scaled = (Decimal(self.amount) * Decimal(factor)).quantize(Decimal(1), rounding=rounding)
        return Money(amount=int(scaled), currency=self.currency)

    def allocate(self, ratios: Sequence[int]) -> list[Money]:
        """Split into ``len(ratios)`` parts proportional to ``ratios`` without losing a minor unit.

        Uses largest-remainder allocation, so the parts always sum exactly to ``self``.
        """
        if not ratios or any(
            isinstance(r, bool) or not isinstance(r, int) or r < 0 for r in ratios
        ):
            raise ValidationError("ratios must be a non-empty sequence of non-negative ints")
        total = sum(ratios)
        if total == 0:
            raise ValidationError("at least one ratio must be positive")
        sign = -1 if self.amount < 0 else 1
        magnitude = abs(self.amount)
        shares = [magnitude * r // total for r in ratios]
        remainders = [magnitude * r % total for r in ratios]
        leftover = magnitude - sum(shares)
        order = sorted(range(len(ratios)), key=lambda i: (-remainders[i], i))
        for i in order[:leftover]:
            shares[i] += 1
        return [Money(amount=sign * s, currency=self.currency) for s in shares]

    def __str__(self) -> str:
        return self.format()
