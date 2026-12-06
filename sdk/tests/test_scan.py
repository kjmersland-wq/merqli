from __future__ import annotations

import asyncio
import functools
from collections.abc import Callable, Coroutine
from typing import Any

import pytest

from merqli.scan import check, discover
from merqli.scan.htmlparse import parse_page
from merqli.scan.models import ScanResult
from tests import site_fixtures as sf


def sync(fn: Callable[..., Coroutine[Any, Any, None]]) -> Callable[..., None]:
    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> None:
        asyncio.run(fn(*args, **kwargs))

    return wrapper


async def run(host: str, site: sf.Site, **extra: sf.Site) -> ScanResult:
    return await check(
        f"https://{host}/",
        transport=sf.transport_for({host: site, **extra}),
        resolver=sf.FakeResolver(),
    )


def status(res: ScanResult, check_id: str) -> str:
    found = res.get(check_id)
    assert found is not None, check_id
    return found.status


@sync
async def test_perfect_site_passes_everything() -> None:
    res = await run("acme.test", sf.PERFECT)
    assert res.error is None
    assert len(res.checks) == 18
    bad = {c.id: c.status for c in res.checks if c.status != "pass"}
    assert bad == {}, bad
    assert res.get("refund_cancellation").data["refund_days"] == "30"  # type: ignore[union-attr]
    assert "paddle" in res.get("mor_clause").data["providers_named"]  # type: ignore[union-attr]


@sync
async def test_missing_refund_page_fails_only_refund() -> None:
    res = await run("acme.test", sf.NO_REFUND)
    assert status(res, "refund_cancellation") == "fail"
    assert status(res, "terms") == "pass"


@sync
async def test_spa_shell_is_unknown_not_fail() -> None:
    res = await run("app.test", sf.SPA_SHELL)
    assert res.spa_shell
    for cid in ("terms", "privacy", "price_visible", "contact", "product_description"):
        assert status(res, cid) in ("unknown", "pass"), cid
    assert not any(c.status == "fail" and c.id not in ("loads_fast",) for c in res.checks), [
        (c.id, c.status) for c in res.checks if c.status == "fail"
    ]


@sync
async def test_parked_domain() -> None:
    res = await run("example.test", sf.PARKED)
    assert status(res, "parked_or_coming_soon") == "fail"


@sync
async def test_free_hosting_domain() -> None:
    res = await run("acme.vercel.app", sf.PERFECT)
    assert status(res, "own_domain") == "fail"
    assert res.get("own_domain").params["host"] == "acme.vercel.app"  # type: ignore[union-attr]


@sync
async def test_bot_challenge_is_blocked_not_dead() -> None:
    res = await run("shop.test", sf.CHALLENGE)
    assert status(res, "not_bot_blocked") == "fail"
    assert status(res, "live_public") == "unknown"
    assert status(res, "terms") == "unknown"


@sync
async def test_lorem_ipsum_privacy_warns() -> None:
    res = await run("acme.test", sf.LOREM_PRIVACY)
    assert status(res, "privacy") == "warn"
    assert status(res, "placeholder_text") == "fail"


@pytest.mark.parametrize(
    ("host", "site"),
    [("notatbok.test", sf.NORWEGIAN), ("notatnik.test", sf.POLISH)],
)
@sync
async def test_localized_sites(host: str, site: sf.Site) -> None:
    res = await run(host, site)
    for cid in ("terms", "privacy", "refund_cancellation", "price_visible", "contact"):
        assert status(res, cid) == "pass", cid
    assert res.get("refund_cancellation").data["refund_days"] == "14"  # type: ignore[union-attr]


@sync
async def test_localized_common_paths_are_discovered_without_links() -> None:
    html = sf.page("Hjem", "<p>" + "Velkommen til oss. " * 20 + "</p>", lang="nb")
    found = discover(parse_page("https://x.test/", html), "https://x.test/")
    assert "https://x.test/vilkar" in found["terms"]
    assert "https://x.test/personvern" in found["privacy"]
    assert sum(len(v) for v in found.values()) <= 8


@sync
async def test_unreachable_host() -> None:
    res = await run("acme.test", sf.PERFECT)  # sanity
    assert res.error is None
    gone = await check(
        "https://nowhere.test/",
        transport=sf.transport_for({}),
        resolver=sf.FakeResolver(),
    )
    assert gone.error is None
    assert status(gone, "live_public") == "fail"


@sync
async def test_unsafe_urls_are_refused_before_any_request() -> None:
    resolver = sf.FakeResolver()
    for url in ("http://127.0.0.1/", "http://169.254.169.254/latest", "file:///etc/passwd",
                "https://user:pw@acme.test/", "http://acme.test:8080/"):  # fmt: skip
        res = await check(
            url, transport=sf.transport_for({"acme.test": sf.PERFECT}), resolver=resolver
        )
        assert res.error, url
        assert res.checks == ()


@sync
async def test_host_resolving_to_private_ip_is_refused() -> None:
    res = await check(
        "https://evil.test/",
        transport=sf.transport_for({"evil.test": sf.PERFECT}),
        resolver=sf.FakeResolver({"evil.test": ["10.0.0.5"]}),
    )
    assert res.error or status(res, "live_public") != "pass"


@sync
async def test_redirect_to_private_target_is_refused() -> None:
    sites = {
        "acme.test": {"/": (302, "->http://169.254.169.254/latest/meta-data")},
    }
    res = await check(
        "https://acme.test/", transport=sf.transport_for(sites), resolver=sf.FakeResolver()
    )
    assert res.error


@sync
async def test_every_result_renders_in_both_languages() -> None:
    from merqli.messages import render

    sites = {
        "acme.test": sf.PERFECT, "a2.test": sf.NO_REFUND, "app.test": sf.SPA_SHELL,
        "example.test": sf.PARKED, "shop.test": sf.CHALLENGE, "l.test": sf.LOREM_PRIVACY,
        "n.test": sf.NORWEGIAN, "p.test": sf.POLISH, "acme.vercel.app": sf.PERFECT,
    }  # fmt: skip
    for host, site in sites.items():
        res = await run(host, site)
        for c in res.checks:
            for lang in ("en", "nb"):
                text = render(lang, c.message_key, c.params)
                assert "{" not in text and text != c.message_key, (host, c.id, lang, text)
