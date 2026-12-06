"""Entitlement rules, the testing-event mapper, ``simulate`` and ``listen``."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from merqli.cli import app
from merqli.entitlements import SqliteEntitlementStore
from merqli.errors import WebhookFormatError
from merqli.init import InitOptions, apply_init, plan_init
from merqli.listen import Listener, is_listening, mask_email
from merqli.simulate import http_sender, run_scenario
from merqli.testing import generate_webhook_secret, sign_webhook
from merqli.testing import testing_mapper as to_event
from merqli.testing_events import build_payload

NOW = 1_800_000_000
SECRET = generate_webhook_secret("dodo", seed=1)


def ev(kind: str, eid: str, created: int = NOW, **data: object):
    return to_event(build_payload(kind, eid, created, **data))


def sub(status: str, eid: str, created: int = NOW, **extra: object):
    kind = "subscription.canceled" if status == "canceled" else "subscription.updated"
    return ev(kind, eid, created, id="sub_1", customer_id="c1", status=status, **extra)


def test_mapper_rejects_malformed_payloads_and_maps_unknown_types() -> None:
    with pytest.raises(WebhookFormatError):
        to_event({"id": "x", "type": "checkout.completed", "created": NOW, "data": {}})
    assert to_event(build_payload("something.else", "e1", NOW)).type == "unknown"


def test_purchase_refund_and_idempotency() -> None:
    store = SqliteEntitlementStore(":memory:")
    buy = ev("checkout.completed", "e1", id="chk_1", customer_id="c1")
    assert store.apply(buy) == "granted" and store.has("c1")
    assert store.apply(buy) == "duplicate"
    refund = ev(
        "refund.created", "e2", id="r1", order_id="chk_1", amount={"amount": 1, "currency": "usd"}
    )
    assert store.apply(refund) == "revoked" and not store.has("c1")
    assert (
        store.apply(
            ev(
                "refund.created",
                "e3",
                id="r2",
                order_id="nope",
                amount={"amount": 1, "currency": "usd"},
            )
        )
        == "unchanged"
    )


def test_named_entitlements_are_separate() -> None:
    store = SqliteEntitlementStore(":memory:")
    store.apply(
        ev("checkout.completed", "e1", id="c", customer_id="c1", metadata={"entitlement": "team"})
    )
    assert store.has("c1", "team") and not store.has("c1", "pro")


def test_subscription_lifecycle_and_period_end() -> None:
    store = SqliteEntitlementStore(":memory:")
    end = datetime.fromtimestamp(NOW, tz=UTC) + timedelta(days=10)
    assert store.apply(sub("active", "e1", NOW)) == "granted"
    assert store.apply(sub("past_due", "e2", NOW + 1)) == "unchanged" and store.has("c1")
    assert (
        store.apply(
            sub(
                "active",
                "e3",
                NOW + 2,
                cancel_at_period_end=True,
                current_period_end=end.isoformat(),
            )
        )
        == "granted"
    )
    assert store.has("c1", now=end - timedelta(days=1))
    assert not store.has("c1", now=end + timedelta(seconds=1))  # access ends with the period
    assert store.apply(sub("canceled", "e4", NOW + 3)) == "revoked"


def test_out_of_order_and_canceled_is_terminal() -> None:
    store = SqliteEntitlementStore(":memory:")
    store.apply(sub("active", "e1", NOW))
    store.apply(sub("canceled", "e2", NOW + 5))
    assert store.apply(sub("active", "e3", NOW + 1)) == "ignored"  # older
    assert store.apply(sub("active", "e4", NOW + 9)) == "ignored"  # newer, but canceled is terminal
    assert not store.has("c1")


def test_unpaid_and_paused_revoke() -> None:
    for status in ("unpaid", "paused"):
        store = SqliteEntitlementStore(":memory:")
        store.apply(sub("active", "e1", NOW))
        assert store.apply(sub(status, "e2", NOW + 1)) == "revoked"


def test_store_persists_in_a_file(tmp_path: Path) -> None:
    path = tmp_path / "b.db"
    SqliteEntitlementStore(path).apply(ev("checkout.completed", "e1", id="c", customer_id="c1"))
    assert SqliteEntitlementStore(path).has("c1")


def _mock(effect: str | None, status: int = 200) -> httpx.MockTransport:
    return httpx.MockTransport(
        lambda r: httpx.Response(status, json={"effect": effect} if effect else {})
    )


def test_simulate_reports_unverified_when_the_receiver_gives_no_effect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport = _mock(None)
    monkeypatch.setattr(
        httpx, "post", lambda url, **kw: httpx.Client(transport=transport).post(url, **kw)
    )
    checks = run_scenario(
        "purchase", url="http://x/h", scheme="dodo", secret=SECRET, send=http_sender(), now=NOW
    )
    assert [c.ok for c in checks] == [None]


def test_simulate_flags_a_receiver_that_accepts_a_bad_signature(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport = _mock("granted")
    monkeypatch.setattr(
        httpx, "post", lambda url, **kw: httpx.Client(transport=transport).post(url, **kw)
    )
    checks = run_scenario(
        "bad-signature", url="http://x/h", scheme="dodo", secret=SECRET, send=http_sender()
    )
    assert [c.ok for c in checks] == [False]


def test_simulate_says_so_when_nothing_listens() -> None:
    checks = run_scenario(
        "purchase",
        url="http://127.0.0.1:9/h",
        scheme="dodo",
        secret=SECRET,
        send=http_sender(timeout=1),
    )
    assert checks[0].ok is False and "not reachable" in checks[0].detail


@pytest.mark.parametrize("scheme", ["dodo", "stripe", "paddle", "freemius", "polar"])
def test_listen_verifies_with_every_scheme_and_all_scenarios_pass(scheme: str) -> None:
    secret = generate_webhook_secret(scheme, seed=3)  # type: ignore[arg-type]
    lines: list[str] = []
    listener = Listener(scheme=scheme, secret=secret, port=0, emit=lines.append)  # type: ignore[arg-type]
    listener.start()
    try:
        url = f"http://127.0.0.1:{listener.port}/"
        for name in (
            "purchase",
            "subscription",
            "refund",
            "license",
            "bad-signature",
            "replay",
            "out-of-order",
        ):
            checks = run_scenario(name, url=url, scheme=scheme, secret=secret)  # type: ignore[arg-type]
            assert all(c.ok is True for c in checks), (scheme, name, checks)
        assert is_listening(listener.port)
    finally:
        listener.stop()
    assert any("signature ok" in line for line in lines) and any(
        "signature FAILED" in line for line in lines
    )


def test_listen_never_prints_bodies_or_emails_and_binds_to_loopback() -> None:
    lines: list[str] = []
    listener = Listener(scheme="dodo", secret=SECRET, port=0, emit=lines.append)
    assert listener.server.server_address[0] == "127.0.0.1"
    listener.start()
    try:
        payload = build_payload(
            "checkout.completed",
            "evt_pii",
            NOW,
            id="chk_anna@example.com",
            customer_id="c1",
            metadata={"note": "card 4242"},
        )
        signed = sign_webhook("dodo", payload, SECRET, timestamp=int(datetime.now(UTC).timestamp()))
        r = httpx.post(
            f"http://127.0.0.1:{listener.port}/", content=signed.body, headers=signed.headers
        )
        assert r.status_code == 200
    finally:
        listener.stop()
    text = "\n".join(lines)
    assert "anna@example.com" not in text and "4242" not in text and "c***@example.com" in text
    assert SECRET not in text


def test_mask_email() -> None:
    assert mask_email("mail anna@example.com now") == "mail a***@example.com now"


def test_cli_simulate_list_unknown_and_missing_secret(tmp_path: Path) -> None:
    runner = CliRunner()
    assert "bad-signature" in runner.invoke(app, ["simulate", "--list"]).output
    result = runner.invoke(app, ["simulate", "--path", str(tmp_path)])
    assert result.exit_code == 2
    apply_init(tmp_path, plan_init(tmp_path, InitOptions()))
    result = runner.invoke(app, ["simulate", "nope", "--path", str(tmp_path)])
    assert result.exit_code == 2


def test_cli_simulate_exit_code_and_no_secret_in_output(tmp_path: Path) -> None:
    apply_init(tmp_path, plan_init(tmp_path, InitOptions()))
    secret = (tmp_path / ".env").read_text().split("MERQLI_WEBHOOK_SECRET=")[1].split()[0]
    listener = Listener(scheme="dodo", secret=secret, port=0, emit=lambda _l: None)
    listener.start()
    try:
        url = f"http://127.0.0.1:{listener.port}/billing/webhook"
        ok = CliRunner().invoke(app, ["simulate", "all", "--url", url, "--path", str(tmp_path)])
        assert ok.exit_code == 0 and "0 failed" in ok.output and secret not in ok.output
    finally:
        listener.stop()
    down = CliRunner().invoke(
        app, ["simulate", "purchase", "--url", "http://127.0.0.1:9/x", "--path", str(tmp_path)]
    )
    assert down.exit_code == 1


def test_cli_is_localized_by_lang(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANG", "nb_NO.UTF-8")
    monkeypatch.delenv("LC_ALL", raising=False)
    import importlib

    import merqli.cli.main as main

    importlib.reload(main)
    try:
        out = CliRunner().invoke(main.app, ["simulate", "--help"]).output
        assert "Send signerte testhendelser" in out
    finally:
        monkeypatch.setenv("LANG", "en_US.UTF-8")
        importlib.reload(main)
