"""Shared types for the connect engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

from pydantic import SecretStr

from merqli.money import Money
from merqli.types import EventType

Mode = Literal["test", "live"]
StepKind = Literal["automated", "manual"]

# The normalized events the generated webhook handler acts on. Adapters map the provider's own
# event names to these; connect registers exactly these (no wildcard subscriptions).
HANDLED_EVENTS: tuple[EventType, ...] = (
    "checkout.completed",
    "order.paid",
    "subscription.created",
    "subscription.updated",
    "subscription.canceled",
    "license.issued",
    "refund.created",
)


@dataclass(frozen=True)
class Step:
    """One step of a connect plan. ``manual`` steps carry exact instructions, never a guess."""

    id: str
    kind: StepKind
    title_key: str
    needs: tuple[str, ...] = ()
    instructions_key: str | None = None
    link: str | None = None  # only a verified https link from the data file
    est_minutes: int = 1
    params: dict[str, str] = field(default_factory=dict)
    found: bool = False  # state says this was done before; the engine will check and reuse


@dataclass(frozen=True)
class ProductRef:
    product_id: str
    price_id: str | None
    created: bool


@dataclass(frozen=True)
class WebhookRef:
    webhook_id: str
    url: str
    secret: SecretStr | None  # only when the provider returns it on create
    created: bool


@dataclass(frozen=True)
class WebhookInfo:
    webhook_id: str
    url: str
    enabled: bool
    events: tuple[str, ...]


class ConnectOps(Protocol):
    """Provider operations. One implementation per provider, in ``providers/<name>/connect.py``.

    Each method a provider cannot do raises ``merqli.errors.UnsupportedError``; the data file's
    ``connect.capabilities`` says which those are. Implementations must never log or return the
    API key. Methods are blocking and use an injected ``httpx.Client``.
    """

    def verify_key(self) -> None:
        """One read-only call. Raises ``AuthError`` when the key is wrong or lacks permission."""

    def find_or_create_product(
        self, *, project_id: str, name: str, price: Money, recurring: bool
    ) -> ProductRef:
        """Find by the ``merqli_project=<id>`` marker, else create."""

    def product_exists(self, product_id: str) -> bool: ...

    def find_or_create_webhook(
        self, *, project_id: str, url: str, events: tuple[str, ...]
    ) -> WebhookRef: ...

    def get_webhook_secret(self, webhook_id: str) -> SecretStr: ...

    def webhook_info(self, webhook_id: str) -> WebhookInfo | None:
        """``None`` when the webhook no longer exists."""

    def update_webhook_url(self, webhook_id: str, url: str) -> None: ...

    def delete_webhook(self, webhook_id: str) -> None: ...

    def create_checkout(self, product: ProductRef) -> str:
        """A checkout URL for a test purchase."""

    def send_test_event(self, webhook_id: str) -> None: ...
