"""``merqli listen``: a tiny local receiver that verifies and describes each incoming event.

Binds to 127.0.0.1 only. Prints the event type, ids and the entitlement effect, never the body, and
masks email addresses. The effect is computed against an in-memory store, so nothing is written.
"""

from __future__ import annotations

import json
import re
import socket
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from merqli.entitlements import SqliteEntitlementStore
from merqli.errors import WebhookError
from merqli.testing import SigningProvider, testing_mapper
from merqli.types import WebhookEvent
from merqli.webhooks import verify_webhook

__all__ = ["Listener", "describe_event", "is_listening", "mask_email"]

HOST = "127.0.0.1"
MAX_BODY = 1_000_000
_EMAIL = re.compile(r"([^\s@,]{1})[^\s@,]*@([^\s@,]+)")


def mask_email(text: str) -> str:
    """``anna@example.com`` becomes ``a***@example.com``."""
    return _EMAIL.sub(r"\1***@\2", text)


def describe_event(event: WebhookEvent, effect: str) -> str:
    parts = [event.type, event.id or "-"]
    obj = event.checkout or event.subscription or event.order or event.entitlement or event.refund
    if obj is not None:
        parts.append(obj.id)
    return mask_email("  ".join(parts) + f"  effect: {effect}")


def is_listening(port: int, host: str = HOST) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


class Listener:
    """Verify, describe and answer. ``emit`` receives one printable line per event."""

    def __init__(
        self,
        *,
        scheme: SigningProvider,
        secret: str,
        port: int = 8787,
        emit: Callable[[str], None] = print,
        store: SqliteEntitlementStore | None = None,
        testing_format: bool = True,
    ) -> None:
        self.scheme: SigningProvider = scheme
        self._secret = secret
        self.emit = emit
        self.store = store or SqliteEntitlementStore(":memory:")
        self.events: list[WebhookEvent] = []
        self.effects: list[str] = []
        self._mapper = testing_mapper if testing_format else None
        listener = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                listener._handle(self)

            def log_message(self, *_args: Any) -> None:  # silence the default access log
                return

        self.server = ThreadingHTTPServer((HOST, port), Handler)
        self.port = self.server.server_address[1]
        self._thread: threading.Thread | None = None

    def _reply(self, h: BaseHTTPRequestHandler, status: int, body: dict[str, Any]) -> None:
        data = json.dumps(body).encode()
        h.send_response(status)
        h.send_header("content-type", "application/json")
        h.send_header("content-length", str(len(data)))
        h.end_headers()
        h.wfile.write(data)

    def _handle(self, h: BaseHTTPRequestHandler) -> None:
        length = int(h.headers.get("content-length") or 0)
        if length > MAX_BODY:
            self._reply(h, 413, {"ok": False})
            return
        body = h.rfile.read(length)
        stamp = datetime.now(UTC).strftime("%H:%M:%S")
        try:
            event = verify_webhook(
                self.scheme, body, dict(h.headers.items()), self._secret, mapper=self._mapper
            )
        except WebhookError as exc:
            self.emit(f"{stamp}  signature FAILED  ({type(exc).__name__})")
            self._reply(h, 400, {"ok": False})
            return
        effect = self.store.apply(event)
        self.events.append(event)
        self.effects.append(effect)
        self.emit(f"{stamp}  signature ok  {describe_event(event, effect)}")
        self._reply(h, 200, {"ok": True, "effect": effect})

    def start(self) -> None:
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()

    def serve_forever(self) -> None:
        self.server.serve_forever()

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
