"""Entitlements from normalized webhook events: a small SQLite store.

The generated ``billing/entitlements.py`` wires this into your project. Rules, in one place:

* Idempotent by ``WebhookEvent.idempotency_key``: a replayed event returns ``"duplicate"``.
* ``checkout.completed``, ``order.paid`` and ``license.issued`` grant; ``refund.created`` revokes
  what that purchase granted; ``subscription.*`` follows the status (``active``/``trialing`` grant,
  ``past_due``/``incomplete`` keep what is there, ``unpaid``/``paused``/``canceled`` revoke).
* Cancel-at-period-end keeps access until ``current_period_end``.
* Out-of-order safe: an event older than the last one seen for the same subscription is ignored,
  and ``canceled`` is terminal, so a late "active" can never bring access back.

The effect words are the same everywhere (receiver reply, ``merqli listen``, ``merqli simulate``).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from merqli.types import WebhookEvent

__all__ = ["DEFAULT_ENTITLEMENT", "Effect", "SqliteEntitlementStore"]

Effect = Literal["granted", "revoked", "unchanged", "duplicate", "ignored"]
DEFAULT_ENTITLEMENT = "pro"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS processed (key TEXT PRIMARY KEY, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS grants (
  customer_id TEXT NOT NULL, name TEXT NOT NULL, source_id TEXT NOT NULL,
  active INTEGER NOT NULL, expires_at TEXT, updated_at TEXT NOT NULL,
  PRIMARY KEY (customer_id, name)
);
CREATE TABLE IF NOT EXISTS subscriptions (
  id TEXT PRIMARY KEY, last_at TEXT, terminal INTEGER NOT NULL DEFAULT 0
);
"""


def _iso(value: datetime | None) -> str | None:
    return value.astimezone(UTC).isoformat() if value else None


class SqliteEntitlementStore:
    """Entitlements in one SQLite file (``":memory:"`` for tests). Safe to create per request."""

    def __init__(self, path: str | Path = "merqli_billing.db") -> None:
        self._path = str(path)
        self._shared: sqlite3.Connection | None = None
        if self._path == ":memory:":
            self._shared = sqlite3.connect(":memory:", check_same_thread=False)
        with self._conn() as db:
            db.executescript(_SCHEMA)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        db = self._shared or sqlite3.connect(self._path)
        try:
            with db:
                yield db
        finally:
            if self._shared is None:
                db.close()

    # -- reads -------------------------------------------------------------------------------

    def has(
        self, customer_id: str, name: str = DEFAULT_ENTITLEMENT, *, now: datetime | None = None
    ) -> bool:
        moment = (now or datetime.now(UTC)).astimezone(UTC).isoformat()
        with self._conn() as db:
            row = db.execute(
                "SELECT active, expires_at FROM grants WHERE customer_id=? AND name=?",
                (customer_id, name),
            ).fetchone()
        if row is None or not row[0]:
            return False
        return row[1] is None or moment < row[1]

    def customers_with(self, name: str = DEFAULT_ENTITLEMENT) -> list[str]:
        with self._conn() as db:
            rows = db.execute(
                "SELECT customer_id FROM grants WHERE name=? AND active=1 ORDER BY customer_id",
                (name,),
            ).fetchall()
        return [r[0] for r in rows]

    # -- writes ------------------------------------------------------------------------------

    def apply(self, event: WebhookEvent, *, now: datetime | None = None) -> Effect:
        """Apply one verified event. Never raises for an event it does not understand."""
        stamp = (now or datetime.now(UTC)).astimezone(UTC).isoformat()
        with self._conn() as db:
            if db.execute(
                "SELECT 1 FROM processed WHERE key=?", (event.idempotency_key,)
            ).fetchone():
                return "duplicate"
            effect = self._apply(db, event, stamp)
            db.execute(
                "INSERT INTO processed (key, at) VALUES (?, ?)", (event.idempotency_key, stamp)
            )
        return effect

    def _grant(
        self,
        db: sqlite3.Connection,
        customer: str,
        name: str,
        source: str,
        stamp: str,
        expires: datetime | None = None,
    ) -> Effect:
        row = db.execute(
            "SELECT active, expires_at FROM grants WHERE customer_id=? AND name=?", (customer, name)
        ).fetchone()
        exp = _iso(expires)
        db.execute(
            "INSERT INTO grants (customer_id, name, source_id, active, expires_at, updated_at) "
            "VALUES (?,?,?,1,?,?) ON CONFLICT(customer_id, name) DO UPDATE SET "
            "source_id=excluded.source_id, active=1, expires_at=excluded.expires_at, "
            "updated_at=excluded.updated_at",
            (customer, name, source, exp, stamp),
        )
        return "unchanged" if row and row[0] and row[1] == exp else "granted"

    def _revoke(
        self, db: sqlite3.Connection, where: str, args: tuple[str, ...], stamp: str
    ) -> Effect:
        cur = db.execute(
            f"UPDATE grants SET active=0, updated_at=? WHERE active=1 AND {where}",
            (stamp, *args),
        )
        return "revoked" if cur.rowcount else "unchanged"

    def _apply(self, db: sqlite3.Connection, event: WebhookEvent, stamp: str) -> Effect:
        kind = event.type
        if kind == "checkout.completed" and event.checkout:
            c = event.checkout
            if not c.customer_id:
                return "ignored"
            return self._grant(
                db, c.customer_id, c.metadata.get("entitlement", DEFAULT_ENTITLEMENT), c.id, stamp
            )
        if kind == "order.paid" and event.order:
            o = event.order
            if not o.customer_id or o.status != "paid":
                return "ignored"
            return self._grant(db, o.customer_id, DEFAULT_ENTITLEMENT, o.id, stamp)
        if kind == "license.issued" and event.entitlement:
            e = event.entitlement
            if not e.customer_id or e.status != "active":
                return "ignored"
            name = e.metadata.get("entitlement", DEFAULT_ENTITLEMENT)
            return self._grant(db, e.customer_id, name, e.id, stamp, e.expires_at)
        if kind == "refund.created" and event.refund:
            if not event.refund.order_id:
                return "ignored"
            return self._revoke(db, "source_id=?", (event.refund.order_id,), stamp)
        if kind.startswith("subscription.") and event.subscription:
            return self._apply_subscription(db, event, stamp)
        return "unchanged"

    def _apply_subscription(
        self, db: sqlite3.Connection, event: WebhookEvent, stamp: str
    ) -> Effect:
        sub = event.subscription
        assert sub is not None
        name = sub.metadata.get("entitlement", DEFAULT_ENTITLEMENT)
        last = _iso(event.occurred_at)
        row = db.execute(
            "SELECT last_at, terminal FROM subscriptions WHERE id=?", (sub.id,)
        ).fetchone()
        if row and (row[1] or (last and row[0] and last < row[0])):
            return "ignored"
        terminal = 1 if sub.status == "canceled" or event.type == "subscription.canceled" else 0
        db.execute(
            "INSERT INTO subscriptions (id, last_at, terminal) VALUES (?,?,?) ON CONFLICT(id) "
            "DO UPDATE SET last_at=excluded.last_at, terminal=excluded.terminal",
            (sub.id, last, terminal),
        )
        if terminal or sub.status in ("unpaid", "paused"):
            return self._revoke(db, "customer_id=? AND name=?", (sub.customer_id, name), stamp)
        if sub.status in ("active", "trialing"):
            until = sub.current_period_end if sub.cancel_at_period_end else None
            return self._grant(db, sub.customer_id, name, sub.id, stamp, until)
        return "unchanged"  # past_due, incomplete: keep what is there
