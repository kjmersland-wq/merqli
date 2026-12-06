"""``check``: match the answers, scan the site, grade readiness, order the fixes."""

from __future__ import annotations

from datetime import date

import httpx

from merqli.match import Answers, Readiness, Recommendation, fix_list, readiness, recommend
from merqli.match.fixes import Fix
from merqli.match.types import ProviderMatch
from merqli.messages import normalize_lang, render
from merqli.scan import check as scan_check
from merqli.scan.models import ScanResult
from merqli.scan.ssrf import Resolver
from merqli.types import MerqliModel

SITE = "https://merqli.com"
# Providers with a guide page. Must equal web/src/guide/providers.ts (a test checks it).
GUIDE_PROVIDERS = ("dodo", "paddle", "polar", "creem", "freemius", "stripe")

_MONTHS = {
    "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    "no": [
        "jan.",
        "feb.",
        "mars",
        "apr.",
        "mai",
        "juni",
        "juli",
        "aug.",
        "sep.",
        "okt.",
        "nov.",
        "des.",
    ],
    "pl": ["sty", "lut", "mar", "kwi", "maj", "cze", "lip", "sie", "wrz", "paź", "lis", "gru"],
    "sv": [
        "jan.",
        "feb.",
        "mars",
        "apr.",
        "maj",
        "juni",
        "juli",
        "aug.",
        "sep.",
        "okt.",
        "nov.",
        "dec.",
    ],
    "de": [
        "Jan.",
        "Feb.",
        "März",
        "Apr.",
        "Mai",
        "Juni",
        "Juli",
        "Aug.",
        "Sept.",
        "Okt.",
        "Nov.",
        "Dez.",
    ],
}
# Languages that write the day with a trailing dot ("6. des. 2026"); mirrors the web format.ts.
_DAY_DOT = frozenset({"no", "de"})


class CheckReport(MerqliModel):
    recommendation: Recommendation
    scan: ScanResult | None = None
    readiness: tuple[Readiness, ...] = ()
    fixes: tuple[Fix, ...] = ()


def format_date(lang: str, value: date) -> str:
    lang = normalize_lang(lang)
    month = _MONTHS[lang][value.month - 1]
    dot = "." if lang in _DAY_DOT else ""
    return f"{value.day}{dot} {month} {value.year}"


def build_report(answers: Answers, scan: ScanResult | None) -> CheckReport:
    """Pure: combine the answers with an (optional) finished scan."""
    rec = recommend(answers)
    if scan is None or scan.error:
        return CheckReport(recommendation=rec, scan=scan)
    candidates = [m for m in (*rec.main, *rec.other_model) if m.status != "not_eligible"]
    ids = [m.provider_id for m in candidates]
    return CheckReport(
        recommendation=rec,
        scan=scan,
        readiness=tuple(readiness(scan, pid) for pid in ids),
        fixes=fix_list(scan, ids),
    )


async def run_check(
    answers: Answers,
    url: str | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    resolver: Resolver | None = None,
    allow_private: bool = False,
) -> CheckReport:
    scan = (
        await scan_check(url, transport=transport, resolver=resolver, allow_private=allow_private)
        if url
        else None
    )
    return build_report(answers, scan)


def _reason_lines(lang: str, match: ProviderMatch) -> list[str]:
    lines = []
    for reason in match.reasons:
        text = render(lang, reason.message_key, reason.params)
        if reason.source_url:
            text += f" ({reason.source_url})"
        lines.append(f"- {text}")
    return lines


def report_markdown(report: CheckReport, lang: str = "en") -> str:
    """The shareable report. Every ``check`` row says where to verify; nothing is hidden."""
    rec = report.recommendation
    out = [f"# {render(lang, 'report.title')}", ""]
    out.append(
        f"_{render(lang, 'report.rules_checked', {'date': format_date(lang, rec.verified_at)})}_"
    )
    out.append("")
    choice = render(lang, f"match.tax.choice.{rec.answers.tax_handling}")
    out += [render(lang, "report.tax_choice", {"choice": choice}), ""]
    if rec.tax_advice is not None:
        advice = rec.tax_advice
        out.append(
            render(
                lang,
                "report.tax_suggestion",
                {
                    "model": render(lang, f"match.tax.model.{advice.recommended}"),
                    "confidence": render(lang, f"match.tax.confidence.{advice.confidence}"),
                },
            )
        )
        out += [f"- {render(lang, r.message_key, r.params)}" for r in advice.reasons]
        out.append("")
    best = next((m for m in rec.main if m.provider_id == rec.best), None)
    if best is None:
        out += [f"**{render(lang, 'report.no_best')}**", ""]
    else:
        out.append(f"## {render(lang, 'report.best', {'provider': best.name})}")
        out += _reason_lines(lang, best)
        out.append("")
    others = [m for m in rec.ranked if m.section != "not_available" and m.provider_id != rec.best]
    if others:
        out += [f"## {render(lang, 'report.others')}", ""]
        for m in others:
            fit = f" - {m.fit}/100" if m.fit is not None else ""
            status = render(lang, f"match.status.{m.status}")
            out.append(f"- **{m.name}** ({status}){fit}")
            if m.status == "needs_check" and m.verify_url:
                out.append(f"  - {render(lang, 'report.verify')}: {m.verify_url}")
        out.append("")
    if rec.not_available or rec.excluded:
        out += [f"## {render(lang, 'report.not_available')}", ""]
        for m in rec.not_available:
            main = m.main_reason
            why = render(lang, main.message_key, main.params) if main else ""
            out.append(f"- **{m.name}**: {why}")
        for ex in rec.excluded:
            out.append(f"- **{ex.name}**: {ex.reason} ({ex.source})")
        out.append("")
    if report.scan is not None:
        out += [f"## {render(lang, 'report.readiness')}", ""]
        if report.scan.error:
            out += [render(lang, f"scan.error.{report.scan.error}"), ""]
        else:
            for r in report.readiness:
                score = render(
                    lang, "readiness.score", {"ready": str(r.ready), "total": str(r.total)}
                )
                if r.total == 0 and not r.items:
                    out.append(f"### {r.provider_name}")
                    out.append(f"- {render(lang, 'readiness.no_requirements')}")
                else:
                    out.append(f"### {r.provider_name}: {score}")
                for item in r.items:
                    mark = render(lang, f"readiness.status.{item.status}")
                    if item.checks:
                        c = item.checks[0]
                        detail = render(lang, c.message_key, c.params)
                        title = render(lang, f"scan.check.{c.id}.title")
                    else:
                        key = item.message_key or "readiness.no_check"
                        detail = render(lang, key)
                        title = render(lang, f"readiness.manual.{item.requirement}.title")
                        if title.startswith("readiness.manual."):
                            title = item.requirement
                    out.append(f"- [{mark}] **{title}**: {detail}")
                if r.source_url:
                    out.append(f"- {render(lang, 'report.provider_rules')}: {r.source_url}")
                out.append("")
            out += [f"_{render(lang, 'readiness.disclaimer')}_", ""]
    if report.fixes:
        out += [f"## {render(lang, 'report.fixes')}", ""]
        for n, fix in enumerate(report.fixes, 1):
            title = render(lang, fix.title_key)
            out.append(f"{n}. **{title}** ({render(lang, f'report.severity.{fix.severity}')})")
            out.append(f"   {render(lang, fix.message_key, fix.params)}")
            for key in fix.checklist_keys:
                out.append(f"   - [ ] {render(lang, key)}")
            if fix.copy_text:
                out += ["", "   > " + fix.copy_text.strip().replace("\n", "\n   > "), ""]
            if fix.source_url:
                out.append(f"   {render(lang, 'report.provider_rules')}: {fix.source_url}")
        out.append("")
    if best is not None:
        out += [f"## {render(lang, 'report.next')}", "", f"`merqli connect {best.provider_id}`", ""]
        if best.provider_id in GUIDE_PROVIDERS:
            url = f"{SITE}{'' if lang == 'en' else f'/{lang}'}/guide/{best.provider_id}"
            out += [render(lang, "report.guide", {"url": url}), ""]
    out += ["---", render(lang, "report.disclaimer"), ""]
    return "\n".join(out)
