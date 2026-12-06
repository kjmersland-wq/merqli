"""Scan result models. Pure data."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from merqli.types import MerqliModel

CheckStatus = Literal["pass", "warn", "fail", "unknown"]

CHECK_IDS: tuple[str, ...] = (
    "live_public",
    "https",
    "loads_fast",
    "not_bot_blocked",
    "not_login_wall",
    "parked_or_coming_soon",
    "own_domain",
    "terms",
    "privacy",
    "refund_cancellation",
    "price_visible",
    "currency_clear",
    "contact",
    "support_email_same_domain",
    "product_description",
    "mor_clause",
    "legal_name_in_terms",
    "placeholder_text",
)


class Evidence(MerqliModel):
    """Where a result came from: a page and a short matched snippet."""

    url: str
    snippet: str | None = None


class CheckResult(MerqliModel):
    """One check. ``message_key`` explains the outcome (see ``messages.<lang>.json``).

    ``unknown`` means "we could not tell", never "failed". ``data`` carries structured extras
    (``load_ms``, ``refund_days``, ``providers_named``, ``methods``).
    """

    id: str
    status: CheckStatus
    message_key: str
    params: dict[str, str] = Field(default_factory=dict)
    evidence: tuple[Evidence, ...] = ()
    data: dict[str, str] = Field(default_factory=dict)


class ScanResult(MerqliModel):
    url: str
    final_url: str | None = None
    error: str | None = None
    """Set only when the scan could not run at all (invalid or unsafe URL, internal failure)."""
    spa_shell: bool = False
    pages: tuple[str, ...] = ()
    checks: tuple[CheckResult, ...] = ()
    elapsed_ms: int = 0

    def get(self, check_id: str) -> CheckResult | None:
        return next((c for c in self.checks if c.id == check_id), None)


class ScanEvent(MerqliModel):
    """One streamed step: a ``check`` as soon as it completes, then ``done`` with everything."""

    kind: Literal["check", "done"]
    check: CheckResult | None = None
    result: ScanResult | None = None
