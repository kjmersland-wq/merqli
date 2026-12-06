"""The readiness checks. Each is a pure function of what was fetched; none knows about providers."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from merqli.scan import keywords as kw
from merqli.scan.fetch import FetchResult
from merqli.scan.htmlparse import Page
from merqli.scan.models import CheckResult, CheckStatus, Evidence

# Every (check, outcome) pair that can occur. Message keys are ``scan.check.<id>.<outcome>`` and a
# test asserts each exists in every language.
OUTCOMES: dict[str, tuple[str, ...]] = {
    "live_public": ("ok", "unreachable", "http_error", "blocked"),
    "https": ("ok", "http_only", "unknown"),
    "loads_fast": ("ok", "slow", "unknown"),
    "not_bot_blocked": ("ok", "blocked", "unknown"),
    "not_login_wall": ("ok", "login_wall", "unknown_spa", "unknown"),
    "parked_or_coming_soon": ("ok", "parked", "unknown_spa", "unknown"),
    "own_domain": ("ok", "free_hosting"),
    "terms": ("ok", "missing", "placeholder", "thin", "unknown_spa", "unknown"),
    "privacy": ("ok", "missing", "placeholder", "thin", "unknown_spa", "unknown"),
    "refund_cancellation": (
        "ok",
        "ok_days",
        "no_refunds",
        "missing",
        "placeholder",
        "thin",
        "unknown_spa",
        "unknown",
    ),
    "price_visible": ("ok", "missing", "unknown_spa", "unknown"),
    "currency_clear": ("ok", "ambiguous", "unknown"),
    "contact": ("ok", "missing", "unknown_spa", "unknown"),
    "support_email_same_domain": ("ok", "different_domain", "missing", "unknown"),
    "product_description": ("ok", "thin", "missing", "unknown_spa", "unknown"),
    "mor_clause": ("ok", "missing", "unknown"),
    "legal_name_in_terms": ("ok", "missing", "unknown"),
    "placeholder_text": ("ok", "found", "unknown_spa", "unknown"),
}


def res(
    check_id: str,
    status: CheckStatus,
    outcome: str,
    *,
    params: dict[str, str] | None = None,
    evidence: tuple[Evidence, ...] = (),
    data: dict[str, str] | None = None,
) -> CheckResult:
    if outcome not in OUTCOMES[check_id]:
        raise ValueError(f"unknown outcome {outcome!r} for {check_id}")
    return CheckResult(
        id=check_id,
        status=status,
        message_key=f"scan.check.{check_id}.{outcome}",
        params=params or {},
        evidence=evidence,
        data=data or {},
    )


@dataclass
class Fetched:
    result: FetchResult
    page: Page


@dataclass
class Ctx:
    input_url: str
    home: Fetched | None
    unreachable_reason: str = ""
    candidates: dict[str, list[str]] = field(default_factory=dict)
    fetched: dict[str, Fetched] = field(default_factory=dict)
    provider_names: Mapping[str, str] = field(default_factory=dict)

    @property
    def home_page(self) -> Page | None:
        return self.home.page if self.home else None

    @property
    def usable(self) -> bool:
        """The home page loaded and is real content (not an error page or a bot challenge)."""
        return bool(self.home and self.home.result.status < 400 and not self.home.result.challenge)

    @property
    def spa(self) -> bool:
        return bool(self.home and self.home.page.is_spa_shell)

    @property
    def final_url(self) -> str:
        return self.home.result.final_url if self.home else self.input_url

    @property
    def host(self) -> str:
        return (urlsplit(self.final_url).hostname or "").lower()


def snip(text: str, start: int, end: int, pad: int = 50) -> str:
    out = text[max(0, start - pad) : min(len(text), end + pad)].strip()
    return out if len(out) <= 160 else out[:157] + "..."


def _ev(url: str, snippet: str | None = None) -> tuple[Evidence, ...]:
    return (Evidence(url=url, snippet=snippet),)


def _no_home(check_id: str) -> CheckResult:
    return res(check_id, "unknown", "unknown")


def _strip_www(host: str) -> str:
    return host[4:] if host.startswith("www.") else host


def _same_site(a: str, b: str) -> bool:
    return _strip_www(a) == _strip_www(b)


def kind_page(ctx: Ctx, kind: str) -> Fetched | None:
    """The first fetched candidate that loaded and reads like a ``kind`` page."""
    words = kw.CONTENT_WORDS.get(kind, ())
    for url in ctx.candidates.get(kind, []):
        got = ctx.fetched.get(url)
        if got is None or got.result.status >= 400 or got.page.is_spa_shell:
            continue
        head = (got.page.title + " " + got.page.text[:1500]).casefold()
        body = got.page.text.casefold()
        if not words or any(w in head for w in words) or sum(body.count(w) for w in words) >= 2:
            return got
    return None


# -- home-page checks -----------------------------------------------------------------------


def check_live_public(ctx: Ctx) -> CheckResult:
    if ctx.home is None:
        return res("live_public", "fail", "unreachable", params={"reason": ctx.unreachable_reason})
    r = ctx.home.result
    if r.challenge or r.status in (401, 403, 429):
        return res(
            "live_public",
            "unknown",
            "blocked",
            params={"status": str(r.status)},
            evidence=_ev(r.final_url),
        )
    if r.status >= 400:
        return res(
            "live_public",
            "fail",
            "http_error",
            params={"status": str(r.status)},
            evidence=_ev(r.final_url),
        )
    return res(
        "live_public", "pass", "ok", params={"status": str(r.status)}, evidence=_ev(r.final_url)
    )


def check_https(ctx: Ctx) -> CheckResult:
    url = ctx.final_url
    if urlsplit(url).scheme == "https":
        return res("https", "pass", "ok", evidence=_ev(url))
    if ctx.home is None:
        return res("https", "unknown", "unknown")
    return res("https", "fail", "http_only", evidence=_ev(url))


def check_loads_fast(ctx: Ctx) -> CheckResult:
    if ctx.home is None:
        return res("loads_fast", "unknown", "unknown")
    ms = ctx.home.result.elapsed_ms
    status: CheckStatus = "pass" if ms <= 5000 else "fail"
    return res(
        "loads_fast",
        status,
        "ok" if ms <= 5000 else "slow",
        params={"ms": str(ms)},
        data={"load_ms": str(ms)},
    )


def check_not_bot_blocked(ctx: Ctx) -> CheckResult:
    if ctx.home is None:
        return res("not_bot_blocked", "unknown", "unknown")
    r = ctx.home.result
    if r.challenge or r.status in (403, 429):
        return res(
            "not_bot_blocked",
            "fail",
            "blocked",
            params={"status": str(r.status)},
            evidence=_ev(r.final_url),
        )
    return res("not_bot_blocked", "pass", "ok")


def check_own_domain(ctx: Ctx) -> CheckResult:
    hosts = {(urlsplit(ctx.input_url).hostname or "").lower(), ctx.host}
    for host in sorted(h for h in hosts if h):
        for suffix in kw.FREE_HOSTING_SUFFIXES:
            if host == suffix or host.endswith("." + suffix):
                return res(
                    "own_domain",
                    "fail",
                    "free_hosting",
                    params={"host": host},
                    evidence=_ev(ctx.final_url),
                )
    return res("own_domain", "pass", "ok")


def check_not_login_wall(ctx: Ctx) -> CheckResult:
    if ctx.home is None:
        return _no_home("not_login_wall")
    r, page = ctx.home.result, ctx.home.page
    path = (urlsplit(r.final_url).path or "").lower()
    if r.status == 401 or any(p in path for p in ("/login", "/signin", "/sign-in", "/auth")):
        return res("not_login_wall", "fail", "login_wall", evidence=_ev(r.final_url))
    if ctx.spa:
        return res("not_login_wall", "unknown", "unknown_spa")
    if page.has_password_input and len(page.text) < 400:
        return res("not_login_wall", "fail", "login_wall", evidence=_ev(r.final_url))
    return res("not_login_wall", "pass", "ok")


def check_parked(ctx: Ctx) -> CheckResult:
    if ctx.home is None or not ctx.usable:
        return _no_home("parked_or_coming_soon")
    if ctx.spa:
        return res("parked_or_coming_soon", "unknown", "unknown_spa")
    text = (ctx.home.page.title + " " + ctx.home.page.text).casefold()
    for phrase in kw.PARKED_PHRASES:
        at = text.find(phrase)
        if at >= 0 and len(ctx.home.page.text) < 2000:
            return res(
                "parked_or_coming_soon",
                "fail",
                "parked",
                evidence=_ev(ctx.final_url, snip(text, at, at + len(phrase))),
            )
    return res("parked_or_coming_soon", "pass", "ok")


# -- content checks -------------------------------------------------------------------------


def _page_check(ctx: Ctx, check_id: str, kind: str) -> CheckResult:
    if ctx.home is None or not ctx.usable:
        return _no_home(check_id)
    got = kind_page(ctx, kind)
    if got is None:
        return (
            res(check_id, "unknown", "unknown_spa") if ctx.spa else res(check_id, "fail", "missing")
        )
    page, url = got.page, got.result.final_url
    placeholder = kw.PLACEHOLDER.search(page.text)
    if placeholder:
        return res(
            check_id,
            "warn",
            "placeholder",
            evidence=_ev(url, snip(page.text, placeholder.start(), placeholder.end())),
        )
    if len(page.text) < 200:
        return res(check_id, "warn", "thin", evidence=_ev(url, page.text[:120]))
    return res(check_id, "pass", "ok", evidence=_ev(url))


def check_terms(ctx: Ctx) -> CheckResult:
    return _page_check(ctx, "terms", "terms")


def check_privacy(ctx: Ctx) -> CheckResult:
    return _page_check(ctx, "privacy", "privacy")


def check_refund(ctx: Ctx) -> CheckResult:
    base = _page_check(ctx, "refund_cancellation", "refund")
    got = kind_page(ctx, "refund")
    if got is None or base.status not in ("pass", "warn"):
        # A refund policy may also live inside the terms page.
        terms = kind_page(ctx, "terms")
        if got is None and terms is not None and base.status == "fail":
            lowered = terms.page.text.casefold()
            if any(w in lowered for w in kw.CONTENT_WORDS["refund"][:6]):
                got = terms
                base = res(
                    "refund_cancellation", "pass", "ok", evidence=_ev(terms.result.final_url)
                )
        if got is None:
            return base
    text = got.page.text
    lowered = text.casefold()
    for phrase in kw.NO_REFUND_PHRASES:
        at = lowered.find(phrase)
        if at >= 0:
            return res(
                "refund_cancellation",
                "warn",
                "no_refunds",
                evidence=_ev(got.result.final_url, snip(text, at, at + len(phrase))),
            )
    if base.status != "pass":
        return base
    for word in ("refund", "money back", "angrerett", "tilbakebet", "zwrot", "widerruf", "return"):
        at = lowered.find(word)
        if at < 0:
            continue
        window = text[max(0, at - 120) : at + 160]
        days = kw.REFUND_DAYS.search(window)
        if days:
            return res(
                "refund_cancellation",
                "pass",
                "ok_days",
                params={"days": days.group(1)},
                evidence=_ev(got.result.final_url, snip(window, days.start(), days.end(), 40)),
                data={"refund_days": days.group(1)},
            )
    return base


def _search_price(ctx: Ctx) -> tuple[str, str, str] | None:
    """``(matched text, page url, page text)`` for the first price on the home or pricing page."""
    pages: list[tuple[str, str]] = []
    if ctx.home:
        pages.append((ctx.home.result.final_url, ctx.home.page.text))
    for url in ctx.candidates.get("pricing", []):
        got = ctx.fetched.get(url)
        if got and got.result.status < 400:
            pages.append((got.result.final_url, got.page.text))
    for url, text in pages:
        found = kw.PRICE.search(text)
        if found:
            return found.group(0), url, text
    return None


def check_price_visible(ctx: Ctx) -> CheckResult:
    if ctx.home is None or not ctx.usable:
        return _no_home("price_visible")
    found = _search_price(ctx)
    if found:
        price, url, text = found
        at = text.find(price)
        return res(
            "price_visible",
            "pass",
            "ok",
            params={"price": price},
            evidence=_ev(url, snip(text, at, at + len(price), 40)),
        )
    return (
        res("price_visible", "unknown", "unknown_spa")
        if ctx.spa
        else res("price_visible", "fail", "missing")
    )


def check_currency_clear(ctx: Ctx) -> CheckResult:
    if ctx.home is None or not ctx.usable:
        return _no_home("currency_clear")
    found = _search_price(ctx)
    if not found:
        return res("currency_clear", "unknown", "unknown")
    price, url, text = found
    if kw.UNAMBIGUOUS_CURRENCY.search(price) or kw.UNAMBIGUOUS_CURRENCY.search(text):
        return res("currency_clear", "pass", "ok", evidence=_ev(url))
    return res("currency_clear", "warn", "ambiguous", params={"price": price}, evidence=_ev(url))


def check_contact(ctx: Ctx) -> CheckResult:
    if ctx.home is None or not ctx.usable:
        return _no_home("contact")
    pages: list[Fetched] = [ctx.home]
    contact = kind_page(ctx, "contact") or next(
        (
            ctx.fetched[u]
            for u in ctx.candidates.get("contact", [])
            if u in ctx.fetched and ctx.fetched[u].result.status < 400
        ),
        None,
    )
    if contact:
        pages.append(contact)
    methods: list[str] = []
    where = ctx.home.result.final_url
    for got in pages:
        if got.page.mailtos and "email" not in methods:
            methods.append("email")
            where = got.result.final_url
        if got.page.tels and "phone" not in methods:
            methods.append("phone")
        if got.page.forms and not got.page.has_password_input and "form" not in methods:
            methods.append("form")
    if methods:
        return res(
            "contact",
            "pass",
            "ok",
            params={"methods": ", ".join(methods)},
            evidence=_ev(where),
            data={"methods": ",".join(methods)},
        )
    return (
        res("contact", "unknown", "unknown_spa") if ctx.spa else res("contact", "fail", "missing")
    )


def _emails(ctx: Ctx) -> list[str]:
    out: list[str] = []
    for got in [ctx.home, *ctx.fetched.values()]:
        if got:
            out.extend(a for a in got.page.mailtos if "@" in a)
    return list(dict.fromkeys(out))


def check_support_email(ctx: Ctx) -> CheckResult:
    if ctx.home is None or not ctx.usable:
        return _no_home("support_email_same_domain")
    emails = _emails(ctx)
    if not emails:
        return (
            res("support_email_same_domain", "unknown", "unknown")
            if ctx.spa
            else res("support_email_same_domain", "fail", "missing")
        )
    host = ctx.host
    for address in emails:
        domain = address.rsplit("@", 1)[1].lower()
        if domain not in kw.FREE_MAIL and (
            _same_site(domain, host) or host.endswith("." + domain) or domain.endswith("." + host)
        ):
            return res(
                "support_email_same_domain",
                "pass",
                "ok",
                params={"domain": domain},
                evidence=_ev(ctx.final_url, address),
            )
    domain = emails[0].rsplit("@", 1)[1].lower()
    return res(
        "support_email_same_domain",
        "warn",
        "different_domain",
        params={"domain": domain},
        evidence=_ev(ctx.final_url, emails[0]),
    )


def check_product_description(ctx: Ctx) -> CheckResult:
    if ctx.home is None or not ctx.usable:
        return _no_home("product_description")
    page = ctx.home.page
    if ctx.spa:
        if len(page.description) >= 30:
            return res(
                "product_description",
                "pass",
                "ok",
                evidence=_ev(ctx.final_url, page.description[:120]),
            )
        return res("product_description", "unknown", "unknown_spa")
    if len(page.description) >= 30 or len(page.text) >= 200:
        return res(
            "product_description",
            "pass",
            "ok",
            evidence=_ev(ctx.final_url, (page.description or page.text)[:120]),
        )
    if len(page.text) >= 30:
        return res(
            "product_description", "warn", "thin", evidence=_ev(ctx.final_url, page.text[:120])
        )
    return res("product_description", "fail", "missing")


def check_mor_clause(ctx: Ctx) -> CheckResult:
    terms = kind_page(ctx, "terms") if ctx.home else None
    if terms is None:
        return res("mor_clause", "unknown", "unknown")
    text = terms.page.text
    lowered = text.casefold()
    named = sorted(pid for pid, name in ctx.provider_names.items() if name.casefold() in lowered)
    for phrase in ("merchant of record", "online reseller"):
        at = lowered.find(phrase)
        if at >= 0:
            return res(
                "mor_clause",
                "pass",
                "ok",
                evidence=_ev(terms.result.final_url, snip(text, at, at + len(phrase))),
                data={"providers_named": ",".join(named)},
            )
    return res(
        "mor_clause",
        "fail",
        "missing",
        evidence=_ev(terms.result.final_url),
        data={"providers_named": ",".join(named)},
    )


def check_legal_name(ctx: Ctx) -> CheckResult:
    terms = kind_page(ctx, "terms") if ctx.home else None
    if terms is None:
        return res("legal_name_in_terms", "unknown", "unknown")
    text = terms.page.text
    for pattern in (kw.LEGAL_SUFFIX, kw.OPERATOR_PHRASE):
        found = pattern.search(text)
        if found:
            return res(
                "legal_name_in_terms",
                "pass",
                "ok",
                evidence=_ev(terms.result.final_url, snip(text, found.start(), found.end())),
            )
    return res("legal_name_in_terms", "fail", "missing", evidence=_ev(terms.result.final_url))


def check_placeholder(ctx: Ctx) -> CheckResult:
    if ctx.home is None or not ctx.usable:
        return _no_home("placeholder_text")
    for got in [ctx.home, *ctx.fetched.values()]:
        if got.result.status >= 400:
            continue
        found = kw.PLACEHOLDER.search(got.page.text)
        if found:
            return res(
                "placeholder_text",
                "fail",
                "found",
                evidence=_ev(got.result.final_url, snip(got.page.text, found.start(), found.end())),
            )
    return (
        res("placeholder_text", "unknown", "unknown_spa")
        if ctx.spa and not ctx.fetched
        else res("placeholder_text", "pass", "ok")
    )


HOME_CHECKS = (
    check_live_public,
    check_https,
    check_loads_fast,
    check_not_bot_blocked,
    check_own_domain,
    check_parked,
    check_not_login_wall,
)
PAGE_CHECKS = (
    check_terms,
    check_privacy,
    check_refund,
    check_price_visible,
    check_currency_clear,
    check_contact,
    check_support_email,
    check_product_description,
    check_mor_clause,
    check_legal_name,
    check_placeholder,
)
