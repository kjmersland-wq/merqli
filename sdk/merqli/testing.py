"""In-memory provider and webhook signing for tests. No network, no sandbox account needed.

* :class:`TestingProvider` implements :class:`~merqli.providers.Provider` in memory. It is seedable
  (deterministic ids) and has an injectable clock. List endpoints page two items at a time so
  pagination code is exercised.
* :func:`sign_webhook` produces a body and headers that pass :func:`merqli.webhooks.verify_webhook`
  for every scheme, so handlers can be tested end to end.
"""

from __future__ import annotations

import base64
import json
import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, TypeVar

from pydantic import SecretStr

from merqli.capabilities import Capabilities
from merqli.errors import NotFoundError, ValidationError
from merqli.testing_events import testing_mapper
from merqli.types import (
    Checkout,
    CheckoutRequest,
    Customer,
    Entitlement,
    EventType,
    Order,
    Page,
    PortalSession,
    Price,
    PriceCreate,
    Product,
    ProductCreate,
    ProviderName,
    SellerOfRecord,
    Subscription,
    SubscriptionStatus,
    WebhookEndpoint,
    can_transition,
)
from merqli.webhooks.crypto import sha256_hex
from merqli.webhooks.freemius import freemius_signature
from merqli.webhooks.paddle import paddle_signature
from merqli.webhooks.standard import standard_signature
from merqli.webhooks.stripe import stripe_signature

__all__ = [
    "SIGNING_PROVIDERS",
    "SignedWebhook",
    "TestingProvider",
    "generate_webhook_secret",
    "sign_webhook",
    "testing_mapper",
]

__test__ = False  # not a pytest class, despite the name

SigningProvider = Literal["stripe", "dodo", "polar", "paddle", "freemius"]
SIGNING_PROVIDERS: tuple[SigningProvider, ...] = ("stripe", "dodo", "polar", "paddle", "freemius")
PAGE_SIZE = 2
_T = TypeVar("_T")


@dataclass(frozen=True)
class SignedWebhook:
    """A request body plus the headers that sign it. Feed both to ``verify_webhook``."""

    body: bytes
    headers: dict[str, str]


def generate_webhook_secret(provider: SigningProvider, *, seed: int | None = None) -> str:
    """A syntactically valid secret for ``provider`` (deterministic when ``seed`` is given)."""
    rng = random.Random(seed) if seed is not None else random.SystemRandom()
    raw = bytes(rng.getrandbits(8) for _ in range(24))
    if provider in ("dodo", "polar"):
        return "whsec_" + base64.b64encode(raw).decode()
    if provider == "stripe":
        return "whsec_" + raw.hex()
    return raw.hex()


def _encode(payload: Mapping[str, Any] | bytes) -> bytes:
    if isinstance(payload, bytes):
        return payload
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sign_webhook(
    provider: SigningProvider,
    payload: Mapping[str, Any] | bytes,
    secret: str | SecretStr,
    *,
    timestamp: int | float | datetime | None = None,
    msg_id: str | None = None,
    legacy_key: bool = False,
) -> SignedWebhook:
    """Sign ``payload`` the way ``provider`` does.

    ``payload`` may be a dict (serialized compactly) or exact bytes. ``timestamp`` defaults to now;
    pass an old value to produce an expired message. ``msg_id`` is the ``webhook-id`` for Dodo and
    Polar (a deterministic default is derived from the body). ``legacy_key`` signs with Polar's
    legacy key scheme. Freemius signs the body only, so ``timestamp`` is ignored.
    """
    body = _encode(payload)
    if isinstance(timestamp, datetime):
        ts = int(timestamp.timestamp())
    elif timestamp is None:
        ts = int(datetime.now(UTC).timestamp())
    else:
        ts = int(timestamp)
    key = secret.get_secret_value() if isinstance(secret, SecretStr) else secret

    if provider == "stripe":
        return SignedWebhook(body, {"Stripe-Signature": stripe_signature(key, body, ts)})
    if provider == "paddle":
        return SignedWebhook(body, {"Paddle-Signature": paddle_signature(key, body, ts)})
    if provider == "freemius":
        return SignedWebhook(body, {"X-Signature": freemius_signature(key, body)})
    if provider in ("dodo", "polar"):
        mid = msg_id or f"msg_{sha256_hex(body)[:24]}"
        sig = standard_signature(
            key, body, msg_id=mid, timestamp=ts, legacy_key=legacy_key and provider == "polar"
        )
        return SignedWebhook(
            body,
            {
                "webhook-id": mid,
                "webhook-timestamp": str(ts),
                "webhook-signature": sig,
            },
        )
    raise ValueError(f"cannot sign webhooks for provider {provider!r}")


class TestingProvider:
    """In-memory :class:`~merqli.providers.Provider`.

    ``seed`` makes ids deterministic; ``clock`` replaces ``datetime.now`` (return aware UTC).
    ``seller_of_record`` picks which kind of provider is simulated.
    """

    __test__ = False

    name: ProviderName = "testing"

    def __init__(
        self,
        *,
        seed: int = 0,
        clock: Callable[[], datetime] | None = None,
        seller_of_record: SellerOfRecord = "provider",
        license_keys: bool = True,
        hosted_checkout: bool = True,
        customer_portal: bool = True,
    ) -> None:
        self.capabilities = Capabilities(
            seller_of_record=seller_of_record,
            hosted_checkout=hosted_checkout,
            customer_portal=customer_portal,
            license_keys=license_keys,
            pause=True,
            pause_behaviors=("void", "keep_as_draft"),
        )
        self._rng = random.Random(seed)
        self._clock = clock or (lambda: datetime.now(UTC))
        self._counter = 0
        self._idem: dict[tuple[str, str], Any] = {}
        self.products: dict[str, Product] = {}
        self.prices: dict[str, Price] = {}
        self.customers: dict[str, Customer] = {}
        self.checkouts: dict[str, Checkout] = {}
        self.subscriptions: dict[str, Subscription] = {}
        self.entitlements: dict[str, Entitlement] = {}
        self.webhooks: dict[str, WebhookEndpoint] = {}
        self.closed = False

    # -- helpers -----------------------------------------------------------------------------
    def now(self) -> datetime:
        return self._clock()

    def _id(self, prefix: str) -> str:
        self._counter += 1
        return f"{prefix}_{self._rng.getrandbits(40):010x}{self._counter:03d}"

    def _once(self, method: str, key: str | None, make: Callable[[], Any]) -> Any:
        if key is None:
            return make()
        slot = (method, key)
        if slot not in self._idem:
            self._idem[slot] = make()
        return self._idem[slot]

    @staticmethod
    def _page(items: list[_T], cursor: str | None) -> Page[_T]:
        try:
            start = int(cursor) if cursor else 0
        except ValueError:
            raise ValidationError("invalid cursor", provider="testing") from None
        chunk = items[start : start + PAGE_SIZE]
        nxt = str(start + PAGE_SIZE) if start + PAGE_SIZE < len(items) else None
        return Page(items=tuple(chunk), next_cursor=nxt)

    @staticmethod
    def _get(store: dict[str, _T], kind: str, key: str) -> _T:
        try:
            return store[key]
        except KeyError:
            raise NotFoundError(f"{kind} not found", provider="testing") from None

    # -- seeding -----------------------------------------------------------------------------
    def seed_customer(self, email: str | None = None, name: str | None = None) -> Customer:
        customer = Customer(
            id=self._id("cus"), provider="testing", email=email, name=name, created_at=self.now()
        )
        self.customers[customer.id] = customer
        return customer

    def seed_subscription(
        self,
        customer_id: str,
        *,
        price_id: str | None = None,
        status: SubscriptionStatus = "active",
    ) -> Subscription:
        self._get(self.customers, "customer", customer_id)
        start = self.now()
        sub = Subscription(
            id=self._id("sub"),
            provider="testing",
            customer_id=customer_id,
            price_id=price_id,
            status=status,
            current_period_start=start,
            current_period_end=start + timedelta(days=30),
        )
        self.subscriptions[sub.id] = sub
        return sub

    def set_subscription_status(
        self, subscription_id: str, status: SubscriptionStatus
    ) -> Subscription:
        """Move a subscription along a legal transition (``canceled`` is terminal)."""
        sub = self._get(self.subscriptions, "subscription", subscription_id)
        if status != sub.status and not can_transition(sub.status, status):
            raise ValidationError(
                f"illegal subscription transition {sub.status} -> {status}", provider="testing"
            )
        updated = sub.model_copy(update={"status": status})
        self.subscriptions[sub.id] = updated
        return updated

    def seed_entitlement(self, customer_id: str, *, license_key: str | None = None) -> Entitlement:
        ent = Entitlement(
            id=self._id("ent"),
            provider="testing",
            status="active",
            customer_id=customer_id,
            license_key=SecretStr(license_key or f"TEST-{self._rng.getrandbits(48):012X}"),
        )
        self.entitlements[ent.id] = ent
        return ent

    # -- Provider protocol -------------------------------------------------------------------
    async def create_product(
        self, request: ProductCreate, *, idempotency_key: str | None = None
    ) -> Product:
        def make() -> Product:
            product = Product(
                id=self._id("prod"),
                provider="testing",
                name=request.name,
                description=request.description,
                metadata=request.metadata,
            )
            self.products[product.id] = product
            return product

        result: Product = self._once("create_product", idempotency_key, make)
        return result

    async def create_price(
        self, request: PriceCreate, *, idempotency_key: str | None = None
    ) -> Price:
        self._get(self.products, "product", request.product_id)

        def make() -> Price:
            price = Price(id=self._id("price"), provider="testing", **request.model_dump())
            self.prices[price.id] = price
            return price

        result: Price = self._once("create_price", idempotency_key, make)
        return result

    async def create_checkout(
        self, request: CheckoutRequest, *, idempotency_key: str | None = None
    ) -> Checkout:
        self._get(self.prices, "price", request.price_id)

        def make() -> Checkout:
            cid = self._id("chk")
            checkout = Checkout(
                id=cid,
                provider="testing",
                url=f"https://checkout.testing.invalid/{cid}",
                price_id=request.price_id,
                customer_id=request.customer_id,
                expires_at=self.now() + timedelta(hours=24),
                metadata=request.metadata,
            )
            self.checkouts[cid] = checkout
            return checkout

        result: Checkout = self._once("create_checkout", idempotency_key, make)
        return result

    async def create_portal_session(
        self, customer_id: str, *, return_url: str | None = None
    ) -> PortalSession:
        self._get(self.customers, "customer", customer_id)
        return PortalSession(
            url=f"https://portal.testing.invalid/{customer_id}",
            customer_id=customer_id,
            expires_at=self.now() + timedelta(hours=1),
        )

    async def get_customer(self, customer_id: str) -> Customer:
        return self._get(self.customers, "customer", customer_id)

    async def get_order(self, order_id: str) -> Order:
        raise NotFoundError("order not found", provider="testing")

    async def get_subscription(self, subscription_id: str) -> Subscription:
        return self._get(self.subscriptions, "subscription", subscription_id)

    async def list_subscriptions(
        self, *, customer_id: str | None = None, cursor: str | None = None
    ) -> Page[Subscription]:
        items = [
            s
            for s in self.subscriptions.values()
            if customer_id is None or s.customer_id == customer_id
        ]
        return self._page(items, cursor)

    async def cancel_subscription(
        self,
        subscription_id: str,
        *,
        at_period_end: bool = True,
        idempotency_key: str | None = None,
    ) -> Subscription:
        def make() -> Subscription:
            sub = self._get(self.subscriptions, "subscription", subscription_id)
            if at_period_end:
                updated = sub.model_copy(update={"cancel_at_period_end": True})
            else:
                now = self.now()
                updated = sub.model_copy(
                    update={"status": "canceled", "canceled_at": now, "ended_at": now}
                )
            self.subscriptions[sub.id] = updated
            return updated

        result: Subscription = self._once(
            f"cancel_subscription:{subscription_id}", idempotency_key, make
        )
        return result

    async def get_entitlement(self, entitlement_id: str) -> Entitlement:
        return self._get(self.entitlements, "entitlement", entitlement_id)

    async def list_entitlements(
        self, *, customer_id: str | None = None, cursor: str | None = None
    ) -> Page[Entitlement]:
        items = [
            e
            for e in self.entitlements.values()
            if customer_id is None or e.customer_id == customer_id
        ]
        return self._page(items, cursor)

    async def validate_license(self, license_key: SecretStr) -> Entitlement:
        wanted = license_key.get_secret_value()
        for ent in self.entitlements.values():
            if ent.license_key is not None and ent.license_key.get_secret_value() == wanted:
                return ent
        raise NotFoundError("license not found", provider="testing")

    async def register_webhook(
        self,
        url: str,
        events: tuple[EventType, ...],
        *,
        idempotency_key: str | None = None,
    ) -> WebhookEndpoint:
        def make() -> WebhookEndpoint:
            # Re-registering the same URL returns the existing endpoint (no duplicates).
            for existing in self.webhooks.values():
                if existing.url == url:
                    return existing
            endpoint = WebhookEndpoint(
                id=self._id("wh"),
                provider="testing",
                url=url,
                events=events,
                secret=SecretStr(generate_webhook_secret("dodo", seed=self._rng.getrandbits(32))),
            )
            self.webhooks[endpoint.id] = endpoint
            return endpoint

        result: WebhookEndpoint = self._once("register_webhook", idempotency_key, make)
        return result

    async def aclose(self) -> None:
        self.closed = True
