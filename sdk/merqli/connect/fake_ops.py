"""A fake provider for tests and docs: an in-memory HTTP API plus a ``ConnectOps`` over it.

``FakeProviderServer`` is an ``httpx.MockTransport`` handler with counters, so tests can assert that
a second run makes zero create calls. ``fake_provider()`` is the data-file entry that goes with it.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx
from pydantic import SecretStr

from merqli.connect.model import ProductRef, WebhookInfo, WebhookRef
from merqli.errors import AuthError, NotFoundError
from merqli.match.data import Provider, load_provider_data
from merqli.money import Money
from merqli.testing import generate_webhook_secret, sign_webhook
from merqli.testing_events import build_payload

__all__ = ["FakeOps", "FakeProviderServer", "fake_provider"]

BASE = "https://fake.invalid"
KEY_TEST = "fake_test_FAKEKEY1234567890"
KEY_LIVE = "fake_live_FAKEKEY1234567890"


def fake_provider() -> Provider:
    """Dodo's data with the id ``fake`` and fake key prefixes. Test events are available by API."""
    base = load_provider_data().get("dodo")
    assert base.connect is not None
    env = {
        **base.connect.test_env,
        "test_key_prefix": "fake_test_",
        "live_key_prefix": "fake_live_",
    }
    caps = {**base.connect.capabilities, "test_event_api": "yes", "webhook_secret": "on_create"}
    connect = base.connect.model_copy(update={"test_env": env, "capabilities": caps})
    return base.model_copy(update={"id": "fake", "name": "Fake", "connect": connect})


class FakeProviderServer:
    """Handles requests for the fake API. ``calls`` records ``METHOD path`` for assertions."""

    def __init__(self, deliver: Callable[[str, bytes, dict[str, str]], None] | None = None) -> None:
        self.products: dict[str, dict[str, Any]] = {}
        self.webhooks: dict[str, dict[str, Any]] = {}
        self.calls: list[str] = []
        self.valid_keys = {KEY_TEST, KEY_LIVE}
        self.deliver = deliver
        self.secret = generate_webhook_secret("dodo", seed=11)
        self._n = 0

    def count(self, prefix: str) -> int:
        return sum(1 for c in self.calls if c.startswith(prefix))

    def _id(self, kind: str) -> str:
        self._n += 1
        return f"{kind}_{self._n}"

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(f"{request.method} {request.url.path}")
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        if token not in self.valid_keys:
            return httpx.Response(401, json={"error": "unauthorized"})
        path, method = request.url.path, request.method
        body: dict[str, Any] = json.loads(request.content) if request.content else {}
        if path == "/me":
            return httpx.Response(200, json={"ok": True})
        if path == "/products" and method == "GET":
            marker = request.url.params.get("marker")
            found = [p for p in self.products.values() if p["marker"] == marker]
            return httpx.Response(200, json={"items": found})
        if path == "/products" and method == "POST":
            pid = self._id("prod")
            self.products[pid] = {"id": pid, "price_id": self._id("price"), **body}
            return httpx.Response(201, json=self.products[pid])
        if path.startswith("/products/") and method == "GET":
            item = self.products.get(path.rsplit("/", 1)[1])
            return httpx.Response(200, json=item) if item else httpx.Response(404)
        if path == "/webhooks" and method == "GET":
            marker = request.url.params.get("marker")
            return httpx.Response(
                200, json={"items": [w for w in self.webhooks.values() if w["marker"] == marker]}
            )
        if path == "/webhooks" and method == "POST":
            wid = self._id("wh")
            self.webhooks[wid] = {"id": wid, "enabled": True, **body}
            return httpx.Response(201, json={**self.webhooks[wid], "secret": self.secret})
        parts = path.strip("/").split("/")
        if parts[0] == "webhooks" and len(parts) >= 2:
            hook = self.webhooks.get(parts[1])
            if hook is None:
                return httpx.Response(404)
            if len(parts) == 2 and method == "GET":
                return httpx.Response(200, json=hook)
            if len(parts) == 2 and method == "PATCH":
                hook.update(body)
                return httpx.Response(200, json=hook)
            if len(parts) == 2 and method == "DELETE":
                del self.webhooks[parts[1]]
                return httpx.Response(204)
            if len(parts) == 3 and parts[2] == "secret":
                return httpx.Response(200, json={"secret": self.secret})
            if len(parts) == 3 and parts[2] == "test" and method == "POST":
                payload = build_payload(
                    "checkout.completed",
                    self._id("evt"),
                    _now(),
                    id=self._id("chk"),
                    customer_id="cus_fake",
                )
                signed = sign_webhook(
                    "dodo", payload, self.secret, timestamp=payload["created"], msg_id=payload["id"]
                )
                if self.deliver:
                    self.deliver(hook["url"], signed.body, signed.headers)
                return httpx.Response(202)
        if path == "/checkouts" and method == "POST":
            return httpx.Response(201, json={"url": f"{BASE}/pay/{body.get('product_id')}"})
        return httpx.Response(404)


def _now() -> int:
    import time

    return int(time.time())


class FakeOps:
    """``ConnectOps`` over :class:`FakeProviderServer`. The key is only used as a header."""

    def __init__(self, key: str, client: httpx.Client) -> None:
        self._client = client
        self._headers = {"authorization": f"Bearer {key}"}

    def _req(self, method: str, path: str, **kw: Any) -> httpx.Response:
        return self._client.request(method, f"{BASE}{path}", headers=self._headers, **kw)

    def verify_key(self) -> None:
        if self._req("GET", "/me").status_code == 401:
            raise AuthError("the provider rejected the key", provider="fake")

    def find_or_create_product(
        self, *, project_id: str, name: str, price: Money, recurring: bool
    ) -> ProductRef:
        marker = f"merqli_project={project_id}"
        found = self._req("GET", "/products", params={"marker": marker}).json()["items"]
        if found:
            return ProductRef(found[0]["id"], found[0].get("price_id"), False)
        made = self._req(
            "POST",
            "/products",
            json={
                "name": name,
                "amount": price.amount,
                "currency": price.currency,
                "recurring": recurring,
                "marker": marker,
            },
        ).json()
        return ProductRef(made["id"], made["price_id"], True)

    def product_exists(self, product_id: str) -> bool:
        return self._req("GET", f"/products/{product_id}").status_code == 200

    def find_or_create_webhook(
        self, *, project_id: str, url: str, events: tuple[str, ...]
    ) -> WebhookRef:
        marker = f"merqli_project={project_id}"
        found = self._req("GET", "/webhooks", params={"marker": marker}).json()["items"]
        if found:
            return WebhookRef(found[0]["id"], found[0]["url"], None, False)
        made = self._req(
            "POST", "/webhooks", json={"url": url, "events": list(events), "marker": marker}
        ).json()
        return WebhookRef(made["id"], made["url"], SecretStr(made["secret"]), True)

    def get_webhook_secret(self, webhook_id: str) -> SecretStr:
        resp = self._req("GET", f"/webhooks/{webhook_id}/secret")
        if resp.status_code == 404:
            raise NotFoundError("webhook not found", provider="fake")
        return SecretStr(resp.json()["secret"])

    def webhook_info(self, webhook_id: str) -> WebhookInfo | None:
        resp = self._req("GET", f"/webhooks/{webhook_id}")
        if resp.status_code == 404:
            return None
        data = resp.json()
        return WebhookInfo(data["id"], data["url"], bool(data["enabled"]), tuple(data["events"]))

    def update_webhook_url(self, webhook_id: str, url: str) -> None:
        self._req("PATCH", f"/webhooks/{webhook_id}", json={"url": url})

    def delete_webhook(self, webhook_id: str) -> None:
        self._req("DELETE", f"/webhooks/{webhook_id}")

    def create_checkout(self, product: ProductRef) -> str:
        return str(
            self._req("POST", "/checkouts", json={"product_id": product.product_id}).json()["url"]
        )

    def send_test_event(self, webhook_id: str) -> None:
        self._req("POST", f"/webhooks/{webhook_id}/test")
