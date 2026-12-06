"""Provider rules: load and validate ``data/providers.yaml``. No provider-specific code lives here.

YAML 1.1 turns bare ``yes``/``no`` into booleans, so the loader maps them back to the strings
``"yes"``/``"no"``. Country codes in lists must be quoted strings (``"NO"``); the loader rejects
anything else so Norway can never silently become ``False``.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from functools import lru_cache
from importlib import resources
from typing import Annotated, Any, Literal

import yaml
from pydantic import BaseModel, BeforeValidator, ConfigDict

Tri = Literal["yes", "no", "check"]
EntityType = Literal["individual", "sole_trader", "company"]
ProductCategory = Literal[
    "saas",
    "downloadable_software",
    "wordpress_plugin_theme",
    "digital_content",
    "ai_app",
    "services",
    "physical_goods",
    "marketplace",
]
ENTITY_TYPES: tuple[EntityType, ...] = ("individual", "sole_trader", "company")
PRODUCT_CATEGORIES: tuple[ProductCategory, ...] = (
    "saas",
    "downloadable_software",
    "wordpress_plugin_theme",
    "digital_content",
    "ai_app",
    "services",
    "physical_goods",
    "marketplace",
)


def _decimal(value: object) -> object:
    if isinstance(value, bool):
        raise ValueError("expected a number")
    if isinstance(value, int | float | str):
        return Decimal(str(value))
    return value


Rate = Annotated[Decimal, BeforeValidator(_decimal)]


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Fees(_Model):
    """Percent rates are ``Decimal`` percentages (``4.0`` means 4%); amounts are USD."""

    percent: Rate | None = None
    fixed_usd: Rate | None = None
    fixed_local: str | None = None
    percent_on_top: Rate | None = None
    builds_on: str | None = None
    quote_only: bool = False  # no published rate: treated like an approximate fee, never "cheapest"
    note: str | None = None


class CountryRule(_Model):
    mode: Literal["list", "check"]
    source: str | None = None
    known_yes: tuple[str, ...] = ()
    known_no: tuple[str, ...] = ()
    default: Tri = "check"


class EntityOverride(_Model):
    individual: Tri | None = None
    sole_trader: Tri | None = None
    company: Tri | None = None
    source: str | None = None
    note: str | None = None


class Requirement(_Model):
    id: str
    level: Literal["required", "recommended", "manual"]
    note: str | None = None
    copy_text: str | None = None
    user_agent: str | None = None


class TestCard(_Model):
    __test__ = False  # not a pytest class

    number: str
    note: str


class Connect(_Model):
    """How Merqli can connect to this provider (milestone 2.5c and the guide, 2.5d).

    Matching and the scanner never read this block. ``capabilities`` values are ``yes`` | ``no`` |
    ``check`` or a specific word (``on_create``, ``separate_call``, ``embedded`` ...). A capability
    is only treated as automated when an operations module for the provider is also registered.
    """

    capabilities: dict[str, str]
    test_env: dict[str, Any]
    python_sdk: dict[str, Any]
    key_permissions: dict[str, Any] = {}
    links: dict[str, Any] = {}
    oauth: dict[str, Any] | None = None
    test_cards: Literal["check"] | tuple[TestCard, ...] = "check"
    golive_manual: tuple[str, ...] = ()
    golive_verified: Tri = "yes"
    sources: tuple[str, ...]


class Payout(_Model):
    """When and how the money arrives; only filled where a source states it."""

    summary: dict[str, str]
    source: str


class Provider(_Model):
    id: str
    name: str
    role: Literal["merchant_of_record", "processor"]
    role_source: str | None = None  # an official page stating the role; ``check`` if none found
    adapter_status: Literal["available", "planned", "none"]
    fees: Fees
    fees_source: str | None = None
    entity: dict[str, Tri]
    entity_source: str | None = None
    entity_note: str | None = None
    entity_overrides: dict[str, EntityOverride] = {}
    countries: CountryRule
    products: dict[str, Tri] = {}
    products_source: str | None = None
    features: dict[str, Tri] = {}
    review_time: dict[str, str] | None = None
    payout: Payout | None = None
    strictness: str | None = None
    connect: Connect | None = None
    site_requirements: tuple[Requirement, ...] = ()
    site_source: str | None = None
    extra_sources: tuple[str, ...] = ()
    verified_at: date

    def source_for(self, group: str) -> tuple[str | None, bool]:
        """``(url, inherited)`` for a rule group: ``fees|entity|countries|products|features|site``.

        A group without its own source inherits the provider's primary source.
        """
        own = {
            "fees": self.fees_source,
            "entity": self.entity_source,
            "countries": self.countries.source,
            "products": self.products_source,
            "site": self.site_source,
        }.get(group)
        if own:
            return own, False
        for fallback in (
            self.fees_source,
            self.site_source,
            self.entity_source,
            self.products_source,
            self.countries.source,
        ):
            if fallback:
                return fallback, True
        return None, True

    def requirement(self, requirement_id: str) -> Requirement | None:
        return next((r for r in self.site_requirements if r.id == requirement_id), None)


class TaxFact(_Model):
    """A sourced tax fact shown next to the tax advice. ``amount`` is integer major units."""

    summary: dict[str, str]
    source: str
    amount: int | None = None
    currency: str | None = None
    confidence: Literal["verified", "secondary", "estimate"] = "verified"


class Excluded(_Model):
    id: str
    name: str
    reason: str
    source: str


class ProviderData(_Model):
    verified_at_default: date
    providers: tuple[Provider, ...]
    excluded: tuple[Excluded, ...] = ()
    tax_context: dict[str, TaxFact] = {}

    def get(self, provider_id: str) -> Provider:
        for provider in self.providers:
            if provider.id == provider_id:
                return provider
        raise KeyError(provider_id)

    @property
    def verified_at(self) -> date:
        """The oldest ``verified_at`` of any provider: what the UI shows as "rules checked"."""
        return min(p.verified_at for p in self.providers)


def _normalize(node: Any, key: str | None = None) -> Any:
    if isinstance(node, bool):
        return "yes" if node else "no"
    if isinstance(node, dict):
        return {str(k): _normalize(v, str(k)) for k, v in node.items()}
    if isinstance(node, list):
        if key in ("known_yes", "known_no"):
            bad = [i for i in node if not (isinstance(i, str) and len(i) == 2 and i.isupper())]
            if bad:
                raise ValueError(
                    f"{key}: country codes must be quoted two-letter strings, got {bad!r} "
                    '(quote "NO": bare NO is boolean false in YAML 1.1)'
                )
        return [_normalize(i, key) for i in node]
    return node


def parse_provider_data(text: str) -> ProviderData:
    raw = yaml.safe_load(text)
    raw = _normalize(raw)
    default = str(raw["verified_at_default"])
    providers = []
    for provider_id, body in raw["providers"].items():
        body = dict(body)
        body.setdefault("verified_at", default)
        providers.append({"id": provider_id, **body})
    excluded = [{"id": k, **v} for k, v in (raw.get("excluded") or {}).items()]
    return ProviderData.model_validate(
        {
            "verified_at_default": default,
            "providers": providers,
            "excluded": excluded,
            "tax_context": raw.get("tax_context") or {},
        }
    )


@lru_cache(maxsize=1)
def load_provider_data() -> ProviderData:
    """Load the packaged provider rules (immutable, cached)."""
    text = (resources.files("merqli.match") / "data" / "providers.yaml").read_text("utf-8")
    return parse_provider_data(text)
