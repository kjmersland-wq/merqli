from __future__ import annotations

import asyncio

import pytest

from merqli.match import fix_list, load_provider_data, readiness
from merqli.match.fixes import fix_keys
from merqli.messages import LANGS, catalog, render
from merqli.scan import check
from merqli.scan.models import ScanResult
from tests import site_fixtures as sf


def scan(host: str, site: sf.Site) -> ScanResult:
    return asyncio.run(
        check(
            f"https://{host}/",
            transport=sf.transport_for({host: site}),
            resolver=sf.FakeResolver(),
        )
    )


def test_perfect_site_is_ready_for_paddle() -> None:
    report = readiness(scan("acme.test", sf.PERFECT), "paddle")
    assert report.verdict == "ready"
    assert report.ready == report.total == 10
    assert any(i.status == "manual" for i in report.items)  # domain approval is never automatic


def test_missing_refund_blocks_dodo_and_is_the_first_fix() -> None:
    res = scan("acme.test", sf.NO_REFUND)
    report = readiness(res, "dodo")
    assert report.verdict == "blocked"
    assert report.blocked == 1
    fixes = fix_list(res, ["dodo", "paddle"])
    assert fixes[0].check_id == "refund_cancellation"
    assert fixes[0].severity == "blocker"
    assert fixes[0].blocks == ("dodo", "paddle")
    assert fixes[0].checklist_keys


def test_paddle_mor_clause_copy_text_is_offered() -> None:
    terms = sf.page(
        "Terms of Service", "<h1>Terms of Service</h1><p>Agreement with Acme AS. " + sf.LONG * 3
    )
    site = {**sf.PERFECT, "/terms": (200, terms)}
    res = scan("acme.test", site)
    fixes = fix_list(res, ["paddle"])
    mor = next(f for f in fixes if f.check_id == "mor_clause")
    assert mor.severity == "blocker"
    assert mor.copy_text and "Paddle" in mor.copy_text
    assert mor.source_url and "paddle" in mor.source_url


def test_terms_naming_another_provider_is_not_a_paddle_pass() -> None:
    terms = sf.page(
        "Terms of Service",
        "<h1>Terms of Service</h1><p>Agreement with Acme AS. Our online reseller and Merchant of "
        "Record is Dodo Payments. " + sf.LONG * 3,
    )
    res = scan("acme.test", {**sf.PERFECT, "/terms": (200, terms)})
    item = next(i for i in readiness(res, "paddle").items if i.requirement == "mor_clause")
    assert item.status == "attention"
    assert item.message_key == "readiness.mor_other_provider"


def test_spa_shell_is_unverified_never_blocked() -> None:
    res = scan("app.test", sf.SPA_SHELL)
    for pid in ("dodo", "paddle", "stripe", "creem"):
        report = readiness(res, pid)
        assert report.blocked == 0 or pid == "creem", pid  # creem: own_domain passes, rest unknown
        assert report.verdict in ("unverified", "almost", "ready"), pid


def test_free_hosting_blocks_creem_and_asks_for_own_domain() -> None:
    res = scan("acme.vercel.app", sf.PERFECT)
    assert readiness(res, "creem").verdict == "blocked"
    fixes = fix_list(res, ["creem"])
    assert fixes[0].check_id == "own_domain"


def test_bot_block_fix_uses_the_provider_user_agent() -> None:
    res = scan("shop.test", sf.CHALLENGE)
    fixes = fix_list(res, ["polar"])
    bot = next(f for f in fixes if f.check_id == "not_bot_blocked")
    assert bot.params["user_agent"].startswith("Polar/")
    assert "Polar/" in render("en", bot.message_key, bot.params)


def test_parked_page_blocks_live_public_requirement() -> None:
    res = scan("example.test", sf.PARKED)
    item = next(i for i in readiness(res, "dodo").items if i.requirement == "live_public")
    assert item.status == "blocked"


def test_provider_without_requirements_has_nothing_to_fix() -> None:
    res = scan("acme.test", sf.NO_REFUND)
    assert readiness(res, "freemius").total == 0
    assert fix_list(res, ["freemius", "stripe_managed_payments"]) == ()


@pytest.mark.parametrize("lang", LANGS)
def test_every_fix_and_readiness_message_exists(lang: str) -> None:
    cat = catalog(lang)
    data = load_provider_data()
    manual = [
        f"readiness.manual.{r.id}"
        for p in data.providers
        for r in p.site_requirements
        if r.level == "manual"
    ]
    manual += [f"{k}.title" for k in manual]
    keys = [
        *fix_keys(),
        *manual,
        "readiness.no_requirements",
        "readiness.disclaimer",
        "readiness.score",
        "readiness.no_check",
    ]
    keys += [
        f"readiness.status.{s}" for s in ("ready", "attention", "blocked", "unverified", "manual")
    ]
    keys += [f"readiness.verdict.{v}" for v in ("ready", "almost", "blocked", "unverified")]
    assert [k for k in keys if k not in cat] == []


def test_every_requirement_maps_to_a_check_or_is_manual() -> None:
    from merqli.scan.models import CHECK_IDS

    for p in load_provider_data().providers:
        for r in p.site_requirements:
            assert r.level == "manual" or r.id in CHECK_IDS, (p.id, r.id)
