"""The connect engine: ``run_connect``, ``run_test_purchase`` and ``run_golive``.

Everything that touches a provider goes through :class:`~merqli.connect.model.ConnectOps`, so the
whole flow is tested against the fake provider. Output is a list of :class:`Line` (a message key
and params, never free text), so the CLI can render it in English or Norwegian. A secret is never
in a line, a message, a log or an exception.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

import httpx

from merqli.connect import keys
from merqli.connect.model import HANDLED_EVENTS, ConnectOps, Mode, ProductRef, Step
from merqli.connect.plan import docs_link, plan
from merqli.connect.registry import OpsFactory
from merqli.connect.state import get_objects, set_objects
from merqli.errors import MerqliError
from merqli.match.data import Provider
from merqli.money import Money

__all__ = [
    "ConnectResult",
    "Line",
    "Observed",
    "TestPurchaseResult",
    "Waiter",
    "run_connect",
    "run_golive",
    "run_test_purchase",
    "validate_public_url",
]

Status = Literal["pass", "fail", "manual", "unknown", "skipped"]


@dataclass(frozen=True)
class Line:
    id: str
    status: Status
    message_key: str
    params: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Observed:
    """A verified event the listener saw: its type and what it did to entitlements."""

    type: str
    effect: str


Waiter = Callable[[float], Observed | None]


@dataclass
class ConnectResult:
    lines: list[Line]
    steps: list[Step]

    @property
    def ok(self) -> bool:
        return all(line.status != "fail" for line in self.lines)


def validate_public_url(url: str, *, allow_private: bool = False) -> str | None:
    """A message key when ``url`` cannot work as a provider webhook URL, else ``None``."""
    parts = urlparse(url)
    if parts.scheme != "https" and not allow_private:
        return "connect.refuse.url_not_https"
    host = (parts.hostname or "").lower()
    if not host:
        return "connect.refuse.url_invalid"
    if not allow_private:
        if host == "localhost" or host.endswith(".local"):
            return "connect.refuse.url_private"
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            return None
        if ip.is_private or ip.is_loopback or ip.is_link_local:
            return "connect.refuse.url_private"
    return None


def _full_url(url: str, webhook_path: str) -> str:
    parts = urlparse(url)
    return url if parts.path not in ("", "/") else url.rstrip("/") + webhook_path


def _price(answers: dict[str, Any]) -> tuple[Money, bool]:
    amount = int(answers.get("price_minor", 2900))
    currency = str(answers.get("currency", "usd"))
    return Money(amount=amount, currency=currency), answers.get("billing") == "subscription"


def _fail(lines: list[Line], line_id: str, exc: Exception) -> None:
    lines.append(Line(line_id, "fail", "connect.line.failed", {"error": type(exc).__name__}))


def run_connect(
    root: Path,
    provider: Provider,
    *,
    mode: Mode = "test",
    answers: dict[str, Any] | None = None,
    state: dict[str, Any] | None = None,
    url: str | None = None,
    key: str | None = None,
    factory: OpsFactory | None = None,
    client: httpx.Client | None = None,
    secret_input: Callable[[], str | None] | None = None,
    confirm: Callable[[Step], bool] | None = None,
    say: Callable[[Step], None] | None = None,
    waiter: Waiter | None = None,
    wait_seconds: float = 30.0,
    dry_run: bool = False,
    update_url: bool = False,
    store: keys.Store = "env",
    allow_unrestricted: bool = False,
    allow_private_url: bool = False,
    webhook_path: str = "/billing/webhook",
    project_id: str = "project",
    prove: bool = True,
) -> ConnectResult:
    """Connect ``provider`` in ``mode``. Safe to re-run: it reuses what it finds."""
    from merqli.init import load_state

    answers = answers or {}
    current = state if state is not None else load_state(root)
    steps = plan(provider, mode, answers, current, has_ops=factory is not None)
    lines: list[Line] = []
    if dry_run:
        return ConnectResult(
            [
                Line(s.id, "skipped", s.title_key, {"kind": s.kind, "minutes": str(s.est_minutes)})
                for s in steps
            ],
            steps,
        )

    full_url = _full_url(url, webhook_path) if url else None
    if full_url:
        bad = validate_public_url(full_url, allow_private=allow_private_url)
        if bad:
            return ConnectResult([Line("url", "fail", bad)], steps)

    ops: ConnectOps | None = None
    if factory is not None:
        if not key:
            return ConnectResult([Line("key", "fail", "connect.refuse.no_key")], steps)
        try:
            note = keys.check_key_mode(provider, key, mode, allow_unrestricted=allow_unrestricted)
        except keys.KeyRefused as refused:
            return ConnectResult([Line("key", "fail", refused.message_key)], steps)
        if note:
            lines.append(Line("mode", "unknown", note))
        keys.store_value(root, keys.env_name(provider.id, mode), key, store)
        ops = factory(key, mode, client)
        try:
            ops.verify_key()
        except MerqliError as exc:
            _fail(lines, "key_works", exc)
            return ConnectResult(lines, steps)
        lines.append(Line("key_works", "pass", "connect.line.key_works"))

    saved = get_objects(root, provider.id, mode)
    webhook_id: str | None = saved.get("webhook_id")
    by_id = {s.id: s for s in steps}

    def manual(step: Step) -> bool:
        if say:
            say(step)
        done = confirm(step) if confirm else True
        lines.append(
            Line(
                step.id, "pass" if done else "manual", "connect.line.manual_done", {"step": step.id}
            )
        )
        return done

    try:
        # product
        if by_id["product"].kind == "automated" and ops:
            price, recurring = _price(answers)
            existing = saved.get("product_id")
            if existing and ops.product_exists(existing):
                lines.append(Line("product", "pass", "connect.line.product_reused"))
            else:
                ref = ops.find_or_create_product(
                    project_id=project_id,
                    name=str(answers.get("name", "Pro")),
                    price=price,
                    recurring=recurring,
                )
                set_objects(
                    root, provider.id, mode, product_id=ref.product_id, price_id=ref.price_id
                )
                lines.append(
                    Line(
                        "product",
                        "pass",
                        "connect.line.product_created"
                        if ref.created
                        else "connect.line.product_reused",
                    )
                )
        elif not manual(by_id["product"]):
            return ConnectResult(lines, steps)

        # webhook + secret
        events = tuple(HANDLED_EVENTS)
        if by_id["webhook"].kind == "automated" and ops:
            if not full_url:
                lines.append(Line("webhook", "fail", "connect.refuse.url_missing"))
                return ConnectResult(lines, steps)
            info = ops.webhook_info(webhook_id) if webhook_id else None
            secret_name = keys.env_name(provider.id, mode, "WEBHOOK_SECRET")
            if info is not None:
                if info.url != full_url:
                    if update_url:
                        ops.update_webhook_url(info.webhook_id, full_url)
                        lines.append(Line("webhook", "pass", "connect.line.webhook_updated"))
                    else:
                        lines.append(Line("webhook", "unknown", "connect.line.webhook_url_differs"))
                else:
                    lines.append(Line("webhook", "pass", "connect.line.webhook_reused"))
                have = keys.stored(root, secret_name)
                if not have:
                    keys.store_value(
                        root,
                        secret_name,
                        ops.get_webhook_secret(info.webhook_id).get_secret_value(),
                        store,
                    )
                webhook_id = info.webhook_id
            else:
                ref_w = ops.find_or_create_webhook(
                    project_id=project_id, url=full_url, events=events
                )
                webhook_id = ref_w.webhook_id
                secret = ref_w.secret or ops.get_webhook_secret(ref_w.webhook_id)
                if ref_w.created or not keys.stored(root, secret_name):
                    keys.store_value(root, secret_name, secret.get_secret_value(), store)
                set_objects(root, provider.id, mode, webhook_id=webhook_id, webhook_url=full_url)
                lines.append(
                    Line(
                        "webhook",
                        "pass",
                        "connect.line.webhook_created"
                        if ref_w.created
                        else "connect.line.webhook_reused",
                    )
                )
            lines.append(Line("secret", "pass", "connect.line.secret_saved"))
        else:
            if not manual(by_id["webhook"]):
                return ConnectResult(lines, steps)
            pasted = secret_input() if secret_input else None
            if not pasted:
                lines.append(Line("secret", "manual", "connect.line.secret_needed"))
                return ConnectResult(lines, steps)
            keys.store_value(
                root, keys.env_name(provider.id, mode, "WEBHOOK_SECRET"), pasted, store
            )
            lines.append(Line("secret", "pass", "connect.line.secret_saved"))
            if full_url:
                set_objects(root, provider.id, mode, webhook_url=full_url)

        # test event + proof
        if not prove:
            pass
        elif by_id["test_event"].kind == "automated" and ops and webhook_id:
            ops.send_test_event(webhook_id)
        elif not manual(by_id["test_event"]):
            return ConnectResult(lines, steps)
    except MerqliError as exc:
        _fail(lines, "provider", exc)
        return ConnectResult(lines, steps)

    if waiter is None:
        lines.append(Line("event", "unknown", "connect.line.event_unwatched"))
        return ConnectResult(lines, steps)
    seen = waiter(wait_seconds)
    if seen is None:
        lines.append(
            Line("event", "fail", "connect.line.event_timeout", {"seconds": str(int(wait_seconds))})
        )
        return ConnectResult(lines, steps)
    lines.append(Line("event", "pass", "connect.line.event_verified", {"type": seen.type}))
    from datetime import UTC, datetime

    set_objects(root, provider.id, mode, last_verified=datetime.now(UTC).isoformat())
    lines.append(
        Line(
            "entitlement",
            "pass" if seen.effect == "granted" else "unknown",
            "connect.line.entitlement_granted"
            if seen.effect == "granted"
            else "connect.line.entitlement_effect",
            {"effect": seen.effect},
        )
    )
    return ConnectResult(lines, steps)


@dataclass
class TestPurchaseResult:
    __test__ = False  # not a pytest class

    lines: list[Line]
    checkout_url: str | None = None
    cards: list[tuple[str, str]] = field(default_factory=list)
    docs: str | None = None

    @property
    def ok(self) -> bool:
        return all(line.status != "fail" for line in self.lines)


def run_test_purchase(
    root: Path,
    provider: Provider,
    *,
    key: str | None,
    factory: OpsFactory | None,
    client: httpx.Client | None = None,
    waiter: Waiter | None = None,
    wait_seconds: float = 120.0,
) -> TestPurchaseResult:
    """A sandbox checkout, the verified test card, and the proof that the event arrived."""
    connect = provider.connect
    result = TestPurchaseResult([], docs=docs_link(provider))
    if connect is None:
        result.lines.append(Line("checkout", "fail", "connect.refuse.no_connect"))
        return result
    if connect.test_cards != "check":
        result.cards = [(c.number, c.note) for c in connect.test_cards]  # only verified cards
    saved = get_objects(root, provider.id, "test")
    can_create = factory is not None and connect.capabilities.get("checkout_create") == "yes"
    if can_create and factory and key and saved.get("product_id"):
        try:
            check = keys.check_key_mode(provider, key, "test")  # test mode only
            del check
            ops = factory(key, "test", client)
            result.checkout_url = ops.create_checkout(
                ProductRef(saved["product_id"], saved.get("price_id"), False)
            )
            result.lines.append(Line("checkout", "pass", "connect.line.checkout_created"))
        except keys.KeyRefused as refused:
            result.lines.append(Line("checkout", "fail", refused.message_key))
            return result
        except MerqliError as exc:
            _fail(result.lines, "checkout", exc)
            return result
    else:
        result.lines.append(Line("checkout", "manual", "connect.line.checkout_manual"))
    if waiter is None:
        result.lines.append(Line("event", "unknown", "connect.line.event_unwatched"))
        return result
    seen = waiter(wait_seconds)
    if seen is None:
        result.lines.append(
            Line("event", "fail", "connect.line.event_timeout", {"seconds": str(int(wait_seconds))})
        )
        return result
    result.lines.append(Line("event", "pass", "connect.line.event_verified", {"type": seen.type}))
    result.lines.append(
        Line(
            "entitlement",
            "pass" if seen.effect == "granted" else "unknown",
            "connect.line.entitlement_granted"
            if seen.effect == "granted"
            else "connect.line.entitlement_effect",
            {"effect": seen.effect},
        )
    )
    return result


@dataclass
class GoLivePlan:
    manual_steps: tuple[str, ...]
    verified: bool
    docs: str | None
    creates: list[str]
    confirm_words: tuple[str, ...]


def golive_plan(provider: Provider, url: str | None) -> GoLivePlan:
    """What ``golive`` will do. Pure; used for the diff and by the MCP dry run."""
    connect = provider.connect
    assert connect is not None
    return GoLivePlan(
        manual_steps=connect.golive_manual,
        verified=connect.golive_verified == "yes",
        docs=docs_link(provider),
        creates=[
            "product",
            "price",
            f"webhook -> {url or '<your public https URL>'}",
            *HANDLED_EVENTS,
        ],
        confirm_words=(provider.name, "GO LIVE"),
    )


def run_golive(
    root: Path,
    provider: Provider,
    *,
    url: str | None,
    typed: str | None,
    ticked: bool,
    key: str | None,
    factory: OpsFactory | None,
    client: httpx.Client | None = None,
    answers: dict[str, Any] | None = None,
    store: keys.Store = "env",
    allow_unrestricted: bool = False,
    allow_private_url: bool = False,
    webhook_path: str = "/billing/webhook",
    project_id: str = "project",
) -> ConnectResult:
    """Create the live objects. Refuses without the ticked checklist and the typed confirmation."""
    gp = golive_plan(provider, url)
    if not ticked:
        return ConnectResult([Line("manual", "fail", "golive.refuse.checklist")], [])
    if typed is None or typed.strip() not in gp.confirm_words:
        return ConnectResult([Line("confirm", "fail", "golive.refuse.not_confirmed")], [])
    if factory is None:
        return ConnectResult([Line("ops", "manual", "golive.manual_only")], [])
    if not url:
        return ConnectResult([Line("url", "fail", "connect.refuse.url_missing")], [])
    return run_connect(
        root,
        provider,
        mode="live",
        answers=answers,
        url=url,
        key=key,
        factory=factory,
        client=client,
        store=store,
        allow_unrestricted=allow_unrestricted,
        allow_private_url=allow_private_url,
        webhook_path=webhook_path,
        project_id=project_id,
        prove=False,  # live: no test events, no waiting, nothing is charged
    )
