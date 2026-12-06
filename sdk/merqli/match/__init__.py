"""Match: which payment providers accept you, and which one fits best. Pure, no network."""

from merqli.match.data import (
    ENTITY_TYPES,
    PRODUCT_CATEGORIES,
    EntityType,
    ProductCategory,
    ProviderData,
    load_provider_data,
)
from merqli.match.engine import recommend
from merqli.match.fees import compute_fee
from merqli.match.fixes import Fix, fix_list
from merqli.match.readiness import Readiness, ReadinessItem, readiness
from merqli.match.types import (
    Answers,
    FeeBreakdown,
    ProviderMatch,
    Reason,
    Recommendation,
)

__all__ = [
    "ENTITY_TYPES",
    "PRODUCT_CATEGORIES",
    "Answers",
    "EntityType",
    "FeeBreakdown",
    "Fix",
    "ProductCategory",
    "ProviderData",
    "ProviderMatch",
    "Readiness",
    "ReadinessItem",
    "Reason",
    "Recommendation",
    "compute_fee",
    "fix_list",
    "load_provider_data",
    "readiness",
    "recommend",
]
