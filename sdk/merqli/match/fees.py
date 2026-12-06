"""Fee math: integer minor units for amounts, ``Decimal`` only for percentage rates."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from merqli.match.data import Provider, ProviderData
from merqli.match.types import FeeBreakdown
from merqli.money import Money

_HUNDRED = Decimal(100)


def _round_minor(value: Decimal) -> int:
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _fee_minor(
    data: ProviderData, provider: Provider, price: Money, notes: list[str], depth: int = 0
) -> Decimal:
    if depth > 3:
        raise ValueError("fees.builds_on is nested too deeply")
    fees = provider.fees
    total = Decimal(0)
    if fees.quote_only:
        notes.append("quote_only")
    if fees.builds_on:
        total += _fee_minor(data, data.get(fees.builds_on), price, notes, depth + 1)
    if fees.percent is not None:
        total += Decimal(price.amount) * fees.percent / _HUNDRED
    if fees.percent_on_top is not None:
        total += Decimal(price.amount) * fees.percent_on_top / _HUNDRED
    if fees.fixed_usd is not None:
        if price.currency == "usd":
            total += fees.fixed_usd * _HUNDRED
        else:
            notes.append("fixed_other_currency")
    if fees.fixed_local is not None and fees.fixed_usd is None:
        notes.append("fixed_local")
    return total


def compute_fee(data: ProviderData, provider: Provider, price: Money) -> FeeBreakdown:
    """What the customer pays, the provider fee and what you keep for one sale at ``price``.

    ``approximate`` is set when part of the fee cannot be expressed in the price currency (a fixed
    local-currency fee, or a USD fixed fee on a non-USD price): the estimate then leaves it out
    rather than inventing an exchange rate.
    """
    notes: list[str] = []
    fee_minor = _round_minor(_fee_minor(data, provider, price, notes))
    fee = Money(amount=fee_minor, currency=price.currency)
    reason = ",".join(sorted(set(notes))) or None
    return FeeBreakdown(
        customer_pays=price,
        provider_fee=fee,
        you_keep=price - fee,
        approximate=reason is not None,
        approximate_reason=reason,
    )
