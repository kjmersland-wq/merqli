"""Per-provider readiness: which of a provider's site requirements the scan satisfies.

Two separate things (see ``docs/MATCH.md``): *fit* comes from the founder's answers, *readiness*
from the URL scan. Nothing here decides fit, and nothing here is an approval from a provider.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from merqli.match.data import ProviderData, Requirement, load_provider_data
from merqli.scan.models import CheckResult, CheckStatus, ScanResult
from merqli.types import MerqliModel

ItemStatus = Literal["ready", "attention", "blocked", "unverified", "manual"]
Verdict = Literal["ready", "almost", "blocked", "unverified"]

# Requirements that are satisfied by a primary check, and can only be made worse by a secondary
# one (a parked page is not "live" in any useful sense). Everything else maps 1:1 by id.
SECONDARY: dict[str, tuple[str, ...]] = {
    "live_public": ("parked_or_coming_soon",),
    "not_login_wall": ("parked_or_coming_soon",),
}
_ORDER: dict[CheckStatus, int] = {"pass": 0, "unknown": 1, "warn": 2, "fail": 3}


class ReadinessItem(MerqliModel):
    requirement: str
    level: Literal["required", "recommended", "manual"]
    status: ItemStatus
    checks: tuple[CheckResult, ...] = ()
    note: str | None = None
    copy_text: str | None = None
    message_key: str | None = None
    """Set for manual items (``readiness.manual.<id>``) and provider-specific outcomes."""
    params: dict[str, str] = Field(default_factory=dict)


class Readiness(MerqliModel):
    provider_id: str
    provider_name: str
    items: tuple[ReadinessItem, ...]
    ready: int
    total: int
    blocked: int
    verdict: Verdict
    source_url: str | None = None
    verified_at: str


def _combined(primary: CheckResult, secondary: list[CheckResult]) -> CheckResult:
    worst = primary
    for extra in secondary:
        if _ORDER[extra.status] >= _ORDER["warn"] and _ORDER[extra.status] > _ORDER[worst.status]:
            worst = extra
    return worst


def _status(level: str, check: CheckResult) -> ItemStatus:
    if check.status == "pass":
        return "ready"
    if check.status == "unknown":
        return "unverified"
    if check.status == "warn":
        return "attention"
    return "blocked" if level == "required" else "attention"


def _item(req: Requirement, scan: ScanResult, provider_id: str) -> ReadinessItem:
    if req.level == "manual":
        return ReadinessItem(
            requirement=req.id,
            level="manual",
            status="manual",
            note=req.note,
            message_key=f"readiness.manual.{req.id}",
        )
    primary = scan.get(req.id)
    if primary is None:
        # A requirement without a matching check is a data error, but never a crash or a fake pass.
        return ReadinessItem(
            requirement=req.id,
            level=req.level,
            status="unverified",
            note=req.note,
            message_key="readiness.no_check",
        )
    secondary = [c for sid in SECONDARY.get(req.id, ()) if (c := scan.get(sid)) is not None]
    chosen = _combined(primary, secondary)
    status = _status(req.level, chosen)
    message_key: str | None = None
    if req.id == "mor_clause" and chosen.status == "pass":
        named = [p for p in chosen.data.get("providers_named", "").split(",") if p]
        if named and provider_id not in named:
            status, message_key = "attention", "readiness.mor_other_provider"
    return ReadinessItem(
        requirement=req.id,
        level=req.level,
        status=status,
        checks=(chosen,),
        note=req.note,
        copy_text=req.copy_text if status in ("blocked", "attention") else None,
        message_key=message_key,
    )


def readiness(scan: ScanResult, provider_id: str, data: ProviderData | None = None) -> Readiness:
    """How ready the scanned site looks for ``provider_id``'s review."""
    data = data or load_provider_data()
    provider = data.get(provider_id)
    items = tuple(_item(req, scan, provider_id) for req in provider.site_requirements)
    counted = [i for i in items if i.status != "manual"]
    ready = sum(1 for i in counted if i.status == "ready")
    blocked = sum(1 for i in counted if i.status == "blocked")
    attention = sum(1 for i in counted if i.status == "attention")
    unverified = sum(1 for i in counted if i.status == "unverified")
    verdict: Verdict
    if not counted:
        verdict = "unverified"
    elif blocked:
        verdict = "blocked"
    elif attention:
        verdict = "almost"
    elif unverified:
        verdict = "unverified"
    else:
        verdict = "ready"
    return Readiness(
        provider_id=provider.id,
        provider_name=provider.name,
        items=items,
        ready=ready,
        total=len(counted),
        blocked=blocked,
        verdict=verdict,
        source_url=provider.site_source,
        verified_at=provider.verified_at.isoformat(),
    )
