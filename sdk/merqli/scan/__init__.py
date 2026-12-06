"""Site readiness scan: fetch a public site and run provider-agnostic checks on it."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Mapping
from urllib.parse import urlsplit

import httpx

from merqli.scan import keywords as kw
from merqli.scan.checks import HOME_CHECKS, PAGE_CHECKS, Ctx, Fetched
from merqli.scan.fetch import Deadline, Fetcher, FetchError
from merqli.scan.htmlparse import Page, internal_links, parse_page
from merqli.scan.models import CHECK_IDS, CheckResult, ScanEvent, ScanResult
from merqli.scan.ssrf import Resolver, UnsafeURLError, normalize_url

__all__ = ["MAX_PAGES", "ScanEvent", "ScanResult", "check", "scan_stream"]

MAX_PAGES = 8
_PER_KIND = 2


def _provider_names() -> Mapping[str, str]:
    # Lazy: ``match`` imports ``scan.models``, so ``scan`` must not import ``match`` at load time.
    from merqli.match import load_provider_data

    return {p.id: p.name for p in load_provider_data().providers}


def discover(home: Page, base: str) -> dict[str, list[str]]:
    """Up to ``MAX_PAGES`` candidate URLs grouped by kind: linked pages first, then common paths."""
    origin = "{0.scheme}://{0.netloc}".format(urlsplit(base))
    per_kind: dict[str, list[str]] = {k: [] for k in kw.KINDS}
    for url, text in internal_links(home, base):
        path = urlsplit(url).path.lower()
        label = text.casefold()
        for kind in kw.KINDS:
            if len(per_kind[kind]) < _PER_KIND and any(
                w in path or w in label for w in kw.LINK_WORDS[kind]
            ):
                per_kind[kind].append(url)
                break
    langs = ["en"] + ([home.lang] if home.lang and home.lang != "en" else [])
    for kind in kw.KINDS:
        if per_kind[kind]:
            continue
        # Localized path first when the page declares a language: it is the likelier hit.
        by_lang = [list(kw.COMMON_PATHS[kind].get(lang, ())) for lang in langs]
        paths = [p for group in by_lang for p in group[:1]] + [p for g in by_lang for p in g[1:]]
        for path in paths:
            if len(per_kind[kind]) < _PER_KIND:
                per_kind[kind].append(origin + path)
    # Cap the total, giving every kind its first candidate before anyone gets a second.
    chosen: list[tuple[str, str]] = []
    for rank in range(_PER_KIND):
        for kind in kw.KINDS:
            if rank < len(per_kind[kind]) and len(chosen) < MAX_PAGES:
                chosen.append((kind, per_kind[kind][rank]))
    out: dict[str, list[str]] = {k: [] for k in kw.KINDS}
    for kind, url in chosen:
        if url not in out[kind]:
            out[kind].append(url)
    return out


async def scan_stream(
    url: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    resolver: Resolver | None = None,
    allow_private: bool = False,
    budget_seconds: float | None = None,
) -> AsyncIterator[ScanEvent]:
    """Yield a ``check`` event as each check completes, then one ``done`` event."""
    started = time.monotonic()
    try:
        normalized = normalize_url(url)
    except UnsafeURLError as exc:
        yield ScanEvent(kind="done", result=ScanResult(url=url, error=exc.code))
        return

    deadline = Deadline(budget_seconds) if budget_seconds else Deadline()
    fetcher = Fetcher(
        deadline=deadline, transport=transport, resolver=resolver, allow_private=allow_private
    )
    results: dict[str, CheckResult] = {}
    ctx = Ctx(input_url=normalized, home=None, provider_names=_provider_names())
    try:
        try:
            got = await fetcher.get(normalized)
            ctx.home = Fetched(got, parse_page(got.final_url, got.text))
        except UnsafeURLError as exc:
            yield ScanEvent(kind="done", result=ScanResult(url=url, error=exc.code))
            return
        except FetchError as exc:
            ctx.unreachable_reason = exc.code

        for fn in HOME_CHECKS:
            result = fn(ctx)
            results[result.id] = result
            yield ScanEvent(kind="check", check=result)

        if ctx.home is not None and ctx.home.result.status < 400 and not ctx.home.result.challenge:
            ctx.candidates = discover(ctx.home.page, ctx.home.result.final_url)

            async def load(page_url: str) -> None:
                try:
                    r = await fetcher.get(page_url)
                except (FetchError, UnsafeURLError):
                    return
                ctx.fetched[page_url] = Fetched(r, parse_page(r.final_url, r.text))

            urls = [u for group in ctx.candidates.values() for u in group]
            await asyncio.gather(*(load(u) for u in dict.fromkeys(urls)))

        for fn in PAGE_CHECKS:
            result = fn(ctx)
            results[result.id] = result
            yield ScanEvent(kind="check", check=result)

        scanned = tuple([ctx.home.result.final_url] if ctx.home else []) + tuple(
            u for u in ctx.fetched if ctx.fetched[u].result.status < 400
        )
        yield ScanEvent(
            kind="done",
            result=ScanResult(
                url=url,
                final_url=ctx.final_url if ctx.home else None,
                spa_shell=ctx.spa,
                pages=scanned,
                checks=tuple(results[i] for i in CHECK_IDS if i in results),
                elapsed_ms=int((time.monotonic() - started) * 1000),
            ),
        )
    finally:
        await fetcher.aclose()


async def check(
    url: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    resolver: Resolver | None = None,
    allow_private: bool = False,
    budget_seconds: float | None = None,
) -> ScanResult:
    """Run the whole scan and return the final result."""
    final: ScanResult | None = None
    async for event in scan_stream(
        url,
        transport=transport,
        resolver=resolver,
        allow_private=allow_private,
        budget_seconds=budget_seconds,
    ):
        if event.kind == "done":
            final = event.result
    if final is None:  # pragma: no cover - scan_stream always ends with ``done``
        return ScanResult(url=url, error="internal")
    return final
