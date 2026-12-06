"""The ordered fix list: what to change on the site, blockers for the best provider first."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from pydantic import Field

from merqli.match.data import ProviderData, load_provider_data
from merqli.match.readiness import Readiness, ReadinessItem, readiness
from merqli.scan.fetch import USER_AGENT
from merqli.scan.models import CHECK_IDS, Evidence, ScanResult
from merqli.types import MerqliModel

# What a good page of each kind contains. Rendered as a checklist under the fix.
CHECKLISTS: dict[str, tuple[str, ...]] = {
    "terms": ("operator", "scope", "payment", "delivery", "liability", "law"),
    "privacy": ("data", "purpose", "processors", "rights", "contact"),
    "refund_cancellation": ("window", "how", "subscription", "contact"),
}


class Fix(MerqliModel):
    check_id: str
    severity: Literal["blocker", "recommended"]
    title_key: str
    message_key: str
    params: dict[str, str] = Field(default_factory=dict)
    blocks: tuple[str, ...]
    """Provider ids whose review this item holds up, best-ranked first."""
    checklist_keys: tuple[str, ...] = ()
    copy_text: str | None = None
    source_url: str | None = None
    evidence: tuple[Evidence, ...] = ()


def fix_keys() -> list[str]:
    """Every message key ``fix_list`` can emit (for catalog coverage tests)."""
    keys = [f"fix.{cid}" for cid in CHECK_IDS]
    keys += [f"fix.checklist.{cid}.{n}" for cid, ns in CHECKLISTS.items() for n in ns]
    return keys


def _fix_for(item: ReadinessItem, report: Readiness, user_agent: str | None) -> Fix | None:
    if not item.checks:
        return None
    check = item.checks[0]
    params = dict(check.params)
    params["provider"] = report.provider_name
    params["user_agent"] = user_agent or USER_AGENT
    return Fix(
        check_id=check.id,
        severity="blocker" if item.status == "blocked" else "recommended",
        title_key=f"scan.check.{check.id}.title",
        message_key=f"fix.{check.id}",
        params=params,
        blocks=(report.provider_id,),
        checklist_keys=tuple(f"fix.checklist.{check.id}.{n}" for n in CHECKLISTS.get(check.id, ())),
        copy_text=item.copy_text,
        source_url=report.source_url,
        evidence=check.evidence,
    )


def fix_list(
    scan: ScanResult,
    provider_ids: Sequence[str],
    data: ProviderData | None = None,
) -> tuple[Fix, ...]:
    """Fixes for ``provider_ids`` (best-ranked first).

    Ordered by the first provider they hold up, then blockers before recommendations, then the
    order the checks run in. A fix shared by several providers lists all of them in ``blocks``.
    """
    data = data or load_provider_data()
    merged: dict[str, Fix] = {}
    rank: dict[str, tuple[int, int, int]] = {}
    for index, pid in enumerate(provider_ids):
        report = readiness(scan, pid, data)
        requirement_ua = {r.id: r.user_agent for r in data.get(pid).site_requirements}
        for item in report.items:
            if item.status not in ("blocked", "attention"):
                continue
            fix = _fix_for(item, report, requirement_ua.get(item.requirement))
            if fix is None:
                continue
            key = fix.check_id
            if key in merged:
                old = merged[key]
                severity = "blocker" if "blocker" in (old.severity, fix.severity) else "recommended"
                merged[key] = old.model_copy(
                    update={
                        "severity": severity,
                        "blocks": (*old.blocks, pid),
                        "copy_text": old.copy_text or fix.copy_text,
                    }
                )
                continue
            merged[key] = fix
            order = CHECK_IDS.index(key) if key in CHECK_IDS else len(CHECK_IDS)
            rank[key] = (index, 0 if fix.severity == "blocker" else 1, order)
    ordered = sorted(merged, key=lambda k: rank[k])
    return tuple(merged[k] for k in ordered)
