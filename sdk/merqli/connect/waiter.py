"""Turn a running :class:`~merqli.listen.Listener` into a ``Waiter`` for the engine."""

from __future__ import annotations

import time

from merqli.connect.engine import Observed, Waiter
from merqli.listen import Listener

__all__ = ["listener_waiter"]


def listener_waiter(listener: Listener) -> Waiter:
    """Wait for the next verified event after this call. Events before it do not count."""
    start = len(listener.events)

    def wait(timeout: float) -> Observed | None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if len(listener.events) > start:
                return Observed(listener.events[start].type, listener.effects[start])
            time.sleep(0.05)
        return None

    return wait
