"""``merqli simulate``: fire realistic fake events at a receiver and check what it answers.

Events are in the testing format (:mod:`merqli.testing_events`) and signed with the real scheme of
the chosen provider through :func:`merqli.testing.sign_webhook`, so the receiver's signature
verification runs for real. No account and no network beyond the receiver URL.

A receiver may report what it did by answering JSON ``{"effect": "granted"}`` (the generated one
does). The effect is checked when present and shown as unverified when absent.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from merqli.testing import SigningProvider, generate_webhook_secret, sign_webhook
from merqli.testing_events import build_payload

__all__ = ["SCENARIOS", "Check", "Reply", "Sender", "http_sender", "run_scenario"]


@dataclass(frozen=True)
class Reply:
    status: int
    effect: str | None = None


@dataclass(frozen=True)
class Check:
    """One line of the checklist. ``ok`` is ``None`` when the receiver gave no effect to verify."""

    label: str
    ok: bool | None
    detail: str


Sender = Callable[[str, bytes, dict[str, str]], Reply]


def http_sender(timeout: float = 10.0) -> Sender:
    def send(url: str, body: bytes, headers: dict[str, str]) -> Reply:
        resp = httpx.post(
            url,
            content=body,
            headers={**headers, "content-type": "application/json"},
            timeout=timeout,
        )
        effect: str | None = None
        try:
            data: Any = resp.json()
            if isinstance(data, dict) and isinstance(data.get("effect"), str):
                effect = data["effect"]
        except ValueError:
            pass
        return Reply(resp.status_code, effect)

    return send


@dataclass(frozen=True)
class _Step:
    label: str
    payload: dict[str, Any]
    expect_status: tuple[int, ...] = (200, 201, 202, 204)
    expect_effect: tuple[str, ...] = ()
    wrong_secret: bool = False
    resend: bool = False  # send the exact previous message again


def _sub(sub_id: str, status: str, created: int, cus: str, **extra: Any) -> dict[str, Any]:
    kind = "subscription.canceled" if status == "canceled" else "subscription.updated"
    return build_payload(
        kind,
        f"evt_{sub_id}_{status}_{created}",
        created,
        id=sub_id,
        customer_id=cus,
        status=status,
        **extra,
    )


def _steps(name: str, nonce: str, now: int) -> list[_Step]:
    def end(days: int) -> str:
        return (datetime.fromtimestamp(now, tz=UTC) + timedelta(days=days)).isoformat()

    cus = f"cus_{nonce}"
    chk = f"chk_{nonce}"
    sub = f"sub_{nonce}"
    purchase = build_payload(
        "checkout.completed", f"evt_{chk}", now, id=chk, customer_id=cus, price_id="price_sim"
    )
    if name == "purchase":
        return [_Step("checkout.completed", purchase, expect_effect=("granted", "unchanged"))]
    if name == "refund":
        refund = build_payload(
            "refund.created",
            f"evt_ref_{nonce}",
            now + 1,
            id=f"ref_{nonce}",
            order_id=chk,
            amount={"amount": 2900, "currency": "usd"},
            initiated_by="merchant",
        )
        return [
            _Step("checkout.completed", purchase, expect_effect=("granted", "unchanged")),
            _Step("refund.created", refund, expect_effect=("revoked",)),
        ]
    if name == "license":
        lic = build_payload(
            "license.issued",
            f"evt_lic_{nonce}",
            now,
            id=f"lic_{nonce}",
            customer_id=cus,
            product_id="prod_sim",
            status="active",
        )
        return [_Step("license.issued", lic, expect_effect=("granted", "unchanged"))]
    if name == "subscription":
        created = build_payload(
            "subscription.created",
            f"evt_{sub}_created",
            now,
            id=sub,
            customer_id=cus,
            status="active",
            current_period_end=end(30),
        )
        return [
            _Step("subscription.created", created, expect_effect=("granted", "unchanged")),
            _Step(
                "renewal",
                _sub(sub, "active", now + 1, cus, current_period_end=end(60)),
                expect_effect=("granted", "unchanged"),
            ),
            _Step("past_due", _sub(sub, "past_due", now + 2, cus), expect_effect=("unchanged",)),
            _Step(
                "cancel at period end",
                _sub(
                    sub,
                    "active",
                    now + 3,
                    cus,
                    current_period_end=end(60),
                    cancel_at_period_end=True,
                ),
                expect_effect=("granted", "unchanged"),
            ),
            _Step(
                "subscription.canceled",
                _sub(sub, "canceled", now + 4, cus),
                expect_effect=("revoked",),
            ),
        ]
    if name == "bad-signature":
        return [
            _Step(
                "signature from another secret is rejected",
                purchase,
                expect_status=(400, 401, 403),
                wrong_secret=True,
            )
        ]
    if name == "replay":
        return [
            _Step("first delivery", purchase, expect_effect=("granted", "unchanged")),
            _Step(
                "same message again: no second grant",
                purchase,
                expect_effect=("duplicate",),
                resend=True,
            ),
        ]
    if name == "out-of-order":
        return [
            _Step(
                "canceled arrives first",
                _sub(sub, "canceled", now, cus),
                expect_effect=("revoked", "unchanged"),
            ),
            _Step(
                "older 'active' arrives late: ignored",
                _sub(sub, "active", now - 60, cus),
                expect_effect=("ignored",),
            ),
        ]
    raise KeyError(name)


SCENARIOS: dict[str, str] = {
    "purchase": "A completed checkout grants access.",
    "subscription": "Create, renew, past due, cancel at period end, cancel.",
    "refund": "A refund takes the access back.",
    "license": "A license is issued.",
    "bad-signature": "A message signed with the wrong secret must be rejected.",
    "replay": "The same message twice must not grant twice.",
    "out-of-order": "A late, older event must not bring access back after a cancel.",
}


def run_scenario(
    name: str,
    *,
    url: str,
    scheme: SigningProvider,
    secret: str,
    send: Sender | None = None,
    nonce: str | None = None,
    now: int | None = None,
) -> list[Check]:
    """Run one scenario and return its checklist."""
    sender = send or http_sender()
    stamp = now if now is not None else int(time.time())
    steps = _steps(name, nonce or f"{stamp:x}_{name.replace('-', '')}", stamp)
    wrong = generate_webhook_secret(scheme, seed=7)
    checks: list[Check] = []
    last: tuple[bytes, dict[str, str]] | None = None
    for step in steps:
        if step.resend and last is not None:
            body, headers = last
        else:
            signed = sign_webhook(
                scheme,
                step.payload,
                wrong if step.wrong_secret else secret,
                timestamp=int(step.payload["created"]),
                msg_id=str(step.payload["id"]),
            )
            body, headers = signed.body, signed.headers
            last = (body, headers)
        try:
            reply = sender(url, body, headers)
        except httpx.HTTPError:
            checks.append(Check(step.label, False, "receiver not reachable"))
            break
        checks.append(_judge(step, reply))
    return checks


def _judge(step: _Step, reply: Reply) -> Check:
    if reply.status not in step.expect_status:
        return Check(step.label, False, f"answered {reply.status}")
    if not step.expect_effect:
        return Check(step.label, True, f"answered {reply.status}")
    if reply.effect is None:
        return Check(step.label, None, f"answered {reply.status}; receiver did not say what it did")
    if reply.effect in step.expect_effect:
        return Check(step.label, True, f"answered {reply.status}, {reply.effect}")
    return Check(
        step.label,
        False,
        f"answered {reply.status}, {reply.effect} (wanted {step.expect_effect[0]})",
    )


def summary_json(checks: list[Check]) -> str:
    return json.dumps([{"label": c.label, "ok": c.ok, "detail": c.detail} for c in checks])
