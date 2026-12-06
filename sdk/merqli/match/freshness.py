"""How old a provider's rules are. ``today`` is an input so results are deterministic in tests."""

from __future__ import annotations

from datetime import UTC, date, datetime

from merqli.match.data import Provider, ProviderData

STALE_AFTER_DAYS = 120


def days_since(verified_at: date, today: date | None = None) -> int:
    return ((today or datetime.now(UTC).date()) - verified_at).days


def is_stale(verified_at: date, today: date | None = None) -> bool:
    """True once the rules are older than ``STALE_AFTER_DAYS`` (exactly 120 days is still fresh)."""
    return days_since(verified_at, today) > STALE_AFTER_DAYS


def stale_providers(data: ProviderData, today: date | None = None) -> list[Provider]:
    return [p for p in data.providers if is_stale(p.verified_at, today)]
