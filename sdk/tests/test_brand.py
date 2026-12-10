"""The brand colours must stay exact, and every web brand asset must exist."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOKENS = (ROOT / "web" / "src" / "styles" / "tokens.css").read_text(encoding="utf-8")
PUBLIC = ROOT / "web" / "public"

BRAND = {
    "--brand-teal": "#0f766e",
    "--brand-ink": "#14161a",
    "--brand-paper": "#f7f4ee",
    "--brand-white": "#ffffff",
}

WEB_ASSETS = [
    "favicon.svg",
    "favicon.ico",
    "favicon-16.png",
    "favicon-32.png",
    "apple-touch-icon.png",
    "android-chrome-192.png",
    "android-chrome-512.png",
    "maskable-512.png",
    "og-image.png",
    "site.webmanifest",
    "logo-horizontal.svg",
    "logo-horizontal-on-dark.svg",
    "icon-square.svg",
]


def test_brand_tokens_are_exact() -> None:
    for name, value in BRAND.items():
        match = re.search(rf"{re.escape(name)}:\s*(#[0-9a-fA-F]{{6}})\s*;", TOKENS)
        assert match, name
        assert match.group(1).lower() == value, name


def test_web_assets_exist_and_are_not_empty() -> None:
    for name in WEB_ASSETS:
        assert (PUBLIC / name).stat().st_size > 0, name


def test_manifest_uses_brand_colours() -> None:
    manifest = json.loads((PUBLIC / "site.webmanifest").read_text(encoding="utf-8"))
    assert manifest["name"] == "Merqli"
    assert manifest["theme_color"].lower() == BRAND["--brand-teal"]
    assert manifest["background_color"].lower() == BRAND["--brand-paper"]


def test_logos_are_outlined_with_no_font_dependency() -> None:
    for name in ("logo-horizontal.svg", "logo-horizontal-on-dark.svg"):
        svg = (PUBLIC / name).read_text(encoding="utf-8")
        assert "<text" not in svg and "font-family" not in svg, name
    assert "#14161A" in (PUBLIC / "logo-horizontal.svg").read_text(encoding="utf-8")
    assert "#F7F4EE" in (PUBLIC / "logo-horizontal-on-dark.svg").read_text(encoding="utf-8")


def test_head_tags() -> None:
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    # The share image differs per language, so it is written by the prerender, not the template.
    assert 'property="og:image"' not in html
    seo = (ROOT / "web" / "src" / "seo.ts").read_text(encoding="utf-8")
    assert "/og/${kind}-${lang}.png" in seo
    assert 'name="theme-color" content="#0F766E"' in html
    # A single site-wide canonical would make /no look like a duplicate of the root. The template
    # only has a marked block; the prerender writes title, canonical, hreflang and og:url per page
    # (web/src/seo.ts).
    assert 'rel="canonical"' not in html
    assert "<!--seo:start-->" in html and "<!--seo:end-->" in html


def test_share_images_exist_per_language_with_exact_pixel_sizes() -> None:
    sizes = {"og": (1200, 630), "x": (1200, 675), "square": (1080, 1080), "story": (1080, 1920)}
    for lang in ("en", "no", "pl", "sv", "de"):
        for kind, (width, height) in sizes.items():
            data = (PUBLIC / "og" / f"{kind}-{lang}.png").read_bytes()
            assert data[:8] == b"\x89PNG\r\n\x1a\n", (kind, lang)
            assert int.from_bytes(data[16:20], "big") == width, (kind, lang)
            assert int.from_bytes(data[20:24], "big") == height, (kind, lang)
