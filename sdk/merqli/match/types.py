"""Models for the matcher. Pure data: no I/O."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, field_validator, model_validator

from merqli.match.data import EntityType, ProductCategory
from merqli.money import Money
from merqli.types import MerqliModel

Billing = Literal["one_time", "subscription", "both"]
Status = Literal["eligible", "needs_check", "not_eligible"]
Section = Literal["main", "other_model", "not_available"]
TaxHandling = Literal["mor", "self", "unsure"]
MonthlySales = Literal["under_20", "20_to_200", "over_200"]
Buyers = Literal["mostly_home_country", "eu", "worldwide"]

DEFAULT_PRICE_MINOR = 2900
DEFAULT_CURRENCY = "usd"


class Answers(MerqliModel):
    """The tap-only answers. Every field is skippable: ``None``/empty means "unknown" and shows up
    as ``needs_check`` rather than being guessed."""

    country: Annotated[str, StringConstraints(strict=True, min_length=2, max_length=2)] | None = (
        None
    )
    entity: EntityType | None = None
    sells: tuple[ProductCategory, ...] = ()
    price_minor: Annotated[int, Field(strict=True, gt=0)] = DEFAULT_PRICE_MINOR
    currency: str = DEFAULT_CURRENCY
    billing: Billing = "both"
    needs_license_keys: bool = False
    tax_handling: TaxHandling = "unsure"
    monthly_sales: MonthlySales | None = None
    buyers: Buyers = "worldwide"

    @model_validator(mode="before")
    @classmethod
    def _legacy_wants_mor(cls, data: object) -> object:
        """``wants_mor`` is accepted for one release: true means ``mor``, false means ``self``."""
        if isinstance(data, dict) and "wants_mor" in data:
            data = dict(data)
            legacy = data.pop("wants_mor")
            if "tax_handling" not in data and isinstance(legacy, bool):
                data["tax_handling"] = "mor" if legacy else "self"
        return data

    @field_validator("country")
    @classmethod
    def _upper(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not (value.isascii() and value.isalpha()):
            raise ValueError("country must be an ISO 3166-1 alpha-2 code")
        return value.upper()

    @field_validator("currency")
    @classmethod
    def _lower(cls, value: str) -> str:
        return value.lower()

    @property
    def price(self) -> Money:
        return Money(amount=self.price_minor, currency=self.currency)


class Reason(MerqliModel):
    """One human-readable reason. ``message_key`` is a key in ``messages.<lang>.json``."""

    code: str
    message_key: str
    params: dict[str, str] = Field(default_factory=dict)
    source_url: str | None = None
    points: int | None = None


class FeeBreakdown(MerqliModel):
    """What happens to one sale. ``customer_pays`` is the listed price before any sales tax."""

    customer_pays: Money
    provider_fee: Money
    you_keep: Money
    approximate: bool = False
    approximate_reason: str | None = None


class ProviderMatch(MerqliModel):
    provider_id: str
    name: str
    role: Literal["merchant_of_record", "processor"]
    status: Status
    section: Section
    fit: int | None = None
    reasons: tuple[Reason, ...] = ()
    main_reason: Reason | None = None
    fee: FeeBreakdown | None = None
    adapter_status: Literal["available", "planned", "none"]
    review_time: dict[str, str] | None = None
    verify_url: str | None = None


class TaxExample(MerqliModel):
    """The cheapest candidate of each model at the answers' price. Never includes tax-work costs."""

    mor_provider_id: str
    mor_fee: FeeBreakdown
    processor_provider_id: str
    processor_fee: FeeBreakdown
    sales_per_month: int | None = None  # a bucket stand-in, for illustration only
    yearly_gap: Money | None = None  # provider fees only, set when neither fee is approximate
    gap_direction: Literal["mor_costs_more", "mor_costs_less"] | None = None
    approximate: bool = False


class TaxAdvice(MerqliModel):
    """Deterministic suggestion for who should handle VAT and sales tax. Not tax advice."""

    recommended: Literal["mor", "self"]
    confidence: Literal["high", "medium", "low"]
    reasons: tuple[Reason, ...]
    example: TaxExample | None = None


class ExcludedProvider(MerqliModel):
    provider_id: str
    name: str
    reason: str
    source: str


class Recommendation(MerqliModel):
    answers: Answers
    best: str | None
    main: tuple[ProviderMatch, ...]
    other_model: tuple[ProviderMatch, ...]
    not_available: tuple[ProviderMatch, ...]
    excluded: tuple[ExcludedProvider, ...]
    verified_at: date
    tax_advice: TaxAdvice | None = None

    @property
    def ranked(self) -> tuple[ProviderMatch, ...]:
        return self.main + self.other_model + self.not_available

    def get(self, provider_id: str) -> ProviderMatch:
        for match in self.ranked:
            if match.provider_id == provider_id:
                return match
        raise KeyError(provider_id)
