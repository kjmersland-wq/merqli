"""What a provider can do. Unsupported features raise; they are never silently dropped."""

from __future__ import annotations

from typing import Literal

from pydantic import model_validator

from merqli.errors import UnsupportedError
from merqli.types import MerqliModel, ProviderName, SellerOfRecord

Feature = Literal["hosted_checkout", "customer_portal", "license_keys", "usage", "oauth", "pause"]
FEATURES: tuple[str, ...] = (
    "hosted_checkout",
    "customer_portal",
    "license_keys",
    "usage",
    "oauth",
    "pause",
)

SELLER_OF_RECORD_BY_PROVIDER: dict[str, SellerOfRecord] = {
    "dodo": "provider",
    "freemius": "provider",
    "paddle": "provider",
    "polar": "provider",
    "stripe": "merchant",
}
"""Fixed by CLAUDE.md. ``"testing"`` is configurable and therefore absent."""


class Capabilities(MerqliModel):
    """Per-provider feature flags. Flags default to ``False``; ``seller_of_record`` is required.

    ``license_keys`` means the *provider* issues native license keys. When it is ``False`` Merqli
    can still keep entitlements itself (``Entitlement.source == "merqli"``).
    """

    seller_of_record: SellerOfRecord
    hosted_checkout: bool = False
    customer_portal: bool = False
    license_keys: bool = False
    usage: bool = False
    oauth: bool = False
    pause: bool = False
    pause_behaviors: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _pause_behaviors_need_pause(self) -> Capabilities:
        if self.pause_behaviors and not self.pause:
            raise ValueError("pause_behaviors requires pause=True")
        return self

    def supports(self, feature: str) -> bool:
        """Whether ``feature`` is supported. Unknown feature names raise ``ValueError``."""
        if feature not in FEATURES:
            raise ValueError(f"unknown feature {feature!r}; known: {', '.join(FEATURES)}")
        return bool(getattr(self, feature))

    def require(self, feature: str, *, provider: ProviderName | str | None = None) -> None:
        """Raise :class:`~merqli.errors.UnsupportedError` unless ``feature`` is supported."""
        if not self.supports(feature):
            raise UnsupportedError(feature, provider=provider)

    @property
    def is_merchant_of_record(self) -> bool:
        """True when the provider (not the founder) is the seller of record."""
        return self.seller_of_record == "provider"
