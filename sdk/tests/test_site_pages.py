"""The public pages a payment-provider reviewer reads: copy, links, SEO files and build wiring."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
LANGS = ("en", "no", "pl", "sv", "de")
PAGES = ("home", "start", "pricing", "docs", "legal", "privacy", "terms", "refund", "contact")


def contact() -> dict[str, str]:
    """The addresses from web/src/contact.ts, the one place that holds them."""
    text = (WEB / "src/contact.ts").read_text(encoding="utf-8")
    return dict(re.findall(r'(\w+): "([^"]+@[^"]+)"', text))


def locale(lang: str) -> dict[str, str]:
    """Locale strings with `{hello}` and `{support}` filled in, as the site shows them."""
    raw = json.loads((ROOT / "locales" / f"{lang}.json").read_text(encoding="utf-8"))
    out = {}
    for key, value in raw.items():
        for name, address in contact().items():
            value = value.replace("{" + name + "}", address)
        out[key] = value
    return out


@pytest.mark.parametrize("lang", LANGS)
def test_every_page_has_title_and_description(lang: str) -> None:
    msgs = locale(lang)
    for page in PAGES:
        title, desc = msgs[f"meta.{page}.title"], msgs[f"meta.{page}.description"]
        assert 10 <= len(title) <= 70, (page, title)
        assert 40 <= len(desc) <= 170, (page, desc)
    assert msgs["meta.notfound.title"]


@pytest.mark.parametrize("lang", LANGS)
def test_no_todo_and_one_contact_address(lang: str) -> None:
    msgs = locale(lang)
    for key, value in msgs.items():
        assert "TODO" not in value, key
    emails = {e for v in msgs.values() for e in re.findall(r"[\w.+-]+@[\w-]+\.\w+", v)}
    assert emails == {"hello@merqli.com", "support@merqli.com"}


@pytest.mark.parametrize("lang", LANGS)
def test_refund_and_terms_cover_one_time_and_subscription(lang: str) -> None:
    msgs = locale(lang)
    text = " ".join(v for k, v in msgs.items() if k.startswith("refund."))
    assert "support@merqli.com" in msgs["refund.how.body"]
    assert "hello@merqli.com" not in text
    assert "2" in msgs["refund.how.body"]  # reply within 2 business days
    assert "14" in msgs["refund.pro.body"]  # 14-day money-back for Pro
    assert (
        "cannot be bought" in msgs["refund.monitor.body"] or lang != "en"
    )  # Monitor is not for sale
    for key in (
        "terms.orders.body",
        "refund.processor.body",
        "privacy.payments.body",
        "legal.payments.body",
    ):
        assert "Polar" in msgs[key]  # Merqli's own sales go through Polar
    for key in (
        "terms.orders.body",
        "refund.processor.body",
        "pricing.note.mor",
        "legal.payments.body",
    ):
        assert (
            "Dodo" in msgs[key] and "Paddle" in msgs[key]
        )  # said to be NOT used for Merqli's own sales
    for key in ("refund.pro.body", "refund.monitor.body", "refund.how.body"):
        assert "paddle.net" not in msgs[key] and "Dodo" not in msgs[key]
    for key in ("terms.orders.body", "refund.processor.body", "pricing.note.mor"):
        assert "Merchant of Record" in msgs[key]
    assert "14" in msgs["terms.refunds.body"]
    for key in ("pricing.soon", "pricing.waitlist.monitor"):
        assert key not in msgs  # Monitor is on sale: no coming-soon, no waitlist
    assert "pricing.plan.monitor.name" in msgs and "pricing.plan.pro.name" in msgs
    for key in ("pricing.note.vat", "pricing.product_id"):
        assert key not in msgs  # no VAT promise, no product ids
    assert "pricing.buy.pro" in msgs and "pricing.monitor.soon" in msgs
    assert "pricing.buy.monitor" not in msgs  # Monitor has no buy or subscribe button


@pytest.mark.parametrize("lang", LANGS)
def test_no_page_says_there_are_no_paid_plans(lang: str) -> None:
    banned = (
        "no paid plans", "nothing is for sale", "sells nothing", "do not sell anything",
        "ingen betalte planer", "ingenting er til salgs", "selger ingenting",
        "nie ma płatnych planów", "nic nie sprzedajemy", "inga betalplaner",
        "keine bezahlten pläne", "verkauft nichts",
    )  # fmt: skip
    for key, value in locale(lang).items():
        for phrase in banned:
            assert phrase not in value.lower(), (key, phrase)


@pytest.mark.parametrize("lang", LANGS)
def test_terms_name_the_operator(lang: str) -> None:
    assert "Kjell Mersland" in locale(lang)["terms.operator.body"]


@pytest.mark.parametrize("lang", LANGS)
def test_contact_page_has_operator_city_and_reply_time(lang: str) -> None:
    msgs = locale(lang)
    assert "Kjell Mersland" in msgs["contact.operator.body"]
    assert "Gąbin" in msgs["contact.operator.body"]
    assert "2" in msgs["contact.reply.body"]
    assert "mailto:hello@merqli.com" in msgs["contact.hello.body"]
    assert "mailto:support@merqli.com" in msgs["contact.support.body"]


def test_footer_links_in_the_agreed_order() -> None:
    layout = (WEB / "src/components/Layout.tsx").read_text()
    order = [
        layout.index(f'path("/{p}")') for p in ("legal", "privacy", "terms", "refund", "contact")
    ]
    assert order == sorted(order)
    assert locale("en")["footer.legal"] == "Legal notice"
    assert [
        locale("no")[f"footer.{k}"] for k in ("legal", "privacy", "terms", "refund", "contact")
    ] == [
        "Juridisk informasjon",
        "Personvern",
        "Vilkår",
        "Refusjon",
        "Kontakt",
    ]
    assert [locale("en")[f"footer.{k}"] for k in ("privacy", "terms", "refund", "contact")] == [
        "Privacy",
        "Terms",
        "Refunds",
        "Contact",
    ]


def test_routes_exist_for_every_page() -> None:
    app = (WEB / "src/App.tsx").read_text()
    for page in ("start", "pricing", "docs", "legal", "privacy", "terms", "refund", "contact"):
        assert f'path="{page}"' in app, page


def test_seo_files() -> None:
    robots = (WEB / "public/robots.txt").read_text()
    assert "Sitemap: https://merqli.com/sitemap.xml" in robots
    assert "Disallow: /\n" not in robots
    script = (WEB / "scripts/prerender.mjs").read_text()
    assert "sitemap.xml" in script and "404.html" in script


def test_build_prerenders_and_ssr_output_is_ignored() -> None:
    build = json.loads((WEB / "package.json").read_text())["scripts"]["build"]
    assert "--ssr" in build and "scripts/prerender.mjs" in build
    assert "web/dist-ssr/" in (ROOT / ".gitignore").read_text()


def test_pages_use_no_hardcoded_price() -> None:
    for name in ("Docs.tsx", "Pricing.tsx"):
        src = (WEB / "src/pages" / name).read_text()
        assert not re.search(r"\$\s?\d", src), name
    for lang in LANGS:
        for key, value in locale(lang).items():
            if key.startswith(("refund.", "terms.", "privacy.", "contact.")):
                assert not re.search(r"[$€]\s?\d|\d\s?(USD|EUR|NOK)", value), key


# "Coming soon" is allowed for plans that are not built yet (config/pricing.json).
BANNED_ON_PUBLIC_PAGES = (
    "draft",
    "pending review",
    "before launch",
    "placeholder",
    "utkast",
    "venter på gjennomgang",
    "før lansering",
    "plassholder",
    "on their way",
    "på vei",
    "wersja robocza",
    "tillfälligt",
    "entwurf",
    "platzhalter",
)


@pytest.mark.parametrize("lang", LANGS)
def test_marketing_and_legal_copy_does_not_call_itself_a_draft(lang: str) -> None:
    for key, value in locale(lang).items():
        if key.startswith(("legal.", "terms.", "privacy.", "refund.", "contact.", "docs.")) or (
            key.startswith(("pricing.", "home.", "meta."))
        ):
            low = value.lower()
            for word in BANNED_ON_PUBLIC_PAGES:
                assert word not in low, (key, word)


def test_api_base_is_one_rule() -> None:
    api = (WEB / "src/start/api.ts").read_text()
    assert "merqli-api.kjmersland.workers.dev" in api
    assert "OWN_DOMAINS" not in api
    assert "workers_dev" in (ROOT / "worker/api/wrangler.jsonc").read_text()


def test_addresses_live_in_one_constant() -> None:
    assert contact() == {"hello": "hello@merqli.com", "support": "support@merqli.com"}
    for path in (WEB / "src").rglob("*.ts*"):
        if path.name != "contact.ts":
            assert "@merqli.com" not in path.read_text(encoding="utf-8"), path
    raw = (ROOT / "locales/en.json").read_text(encoding="utf-8")
    assert "@merqli.com" not in raw  # strings use {hello} and {support}


def test_google_search_console_verification_file() -> None:
    """Search Console checks this exact file at the site root; keep name and content."""
    f = ROOT / "web/public/googleb69a69238e62ab6c.html"
    assert f.read_text().strip() == "google-site-verification: googleb69a69238e62ab6c.html"
