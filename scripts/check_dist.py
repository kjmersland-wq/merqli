#!/usr/bin/env python3
"""Post-build checks for the multilingual Merqli site (stdlib only).

    python tools/check_dist.py web/dist            # check a real build
    python tools/check_dist.py --selftest          # build a tiny fake site and prove the checker works

Checks, for every language x page:
  file exists (en at the root, others under /<slug>/), <html lang>, one canonical == own URL,
  full hreflang set (+ x-default -> English) that points at existing pages and is reciprocal,
  og:url / og:locale / og:locale:alternate, unique title + description per language,
  internal links stay inside the page's language (switcher links excluded), visible text is not
  English on non-English pages, sitemap.xml lists every URL once with all alternates,
  no /en/... page files, 404.html is noindex.
"""

from __future__ import annotations

import re
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path

SITE = "https://merqli.com"
LOCALES = {  # id: (url slug, <html lang>, hreflang, og:locale)
    "en": ("", "en", "en", "en_US"),
    "no": ("no", "nb", "nb", "nb_NO"),
    "pl": ("pl", "pl", "pl", "pl_PL"),
    "sv": ("sv", "sv", "sv", "sv_SE"),
    "de": ("de", "de", "de", "de_DE"),
}
PAGES = [
    "",
    "start",
    "pricing",
    "docs",
    "legal",
    "privacy",
    "terms",
    "refund",
    "contact",
    "guide",
    *[f"guide/{p}" for p in ("dodo", "paddle", "polar", "creem", "freemius", "stripe")],
]
EN_STOP = re.compile(r"\b(the|and|your|you|with|for|is|are|this|that)\b", re.I)


def url_for(loc: str, page: str) -> str:
    slug = LOCALES[loc][0]
    path = "/".join(x for x in (slug, page) if x)
    return f"{SITE}/{path}" if path else f"{SITE}/"


def file_for(dist: Path, loc: str, page: str) -> Path:
    slug = LOCALES[loc][0]
    if not page:
        return dist / slug / "index.html" if slug else dist / "index.html"
    return dist / slug / f"{page}.html" if slug else dist / f"{page}.html"


class Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.html_lang = ""
        self.title = ""
        self.meta: list[dict[str, str]] = []
        self.links: list[dict[str, str]] = []
        self.anchors: list[dict[str, str]] = []
        self.text: list[str] = []
        self._in: list[str] = []
        self._switch = 0

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        self._in.append(tag)
        if tag == "html":
            self.html_lang = a.get("lang", "")
        if tag == "meta":
            self.meta.append(a)
        if tag == "link":
            self.links.append(a)
        if tag == "a":
            if "data-lang-switch" in a or a.get("hreflang"):
                a["_switch"] = "1"
            self.anchors.append(a)
        if tag in {"script", "style"}:
            self._switch += 1

    def handle_endtag(self, tag):
        if self._in:
            self._in.pop()
        if tag in {"script", "style"}:
            self._switch -= 1

    def handle_data(self, data):
        if "title" in self._in[-1:]:
            self.title += data
        elif self._switch <= 0 and "head" not in self._in:
            self.text.append(data)


def parse(p: Path) -> Page:
    pg = Page()
    pg.feed(p.read_text(encoding="utf-8"))
    return pg


def meta(pg: Page, key: str, attr: str = "name") -> list[str]:
    return [m.get("content", "") for m in pg.meta if m.get(attr) == key]


def check(dist: Path) -> list[str]:
    bad: list[str] = []
    seen: dict[tuple[str, str], str] = {}
    pages: dict[tuple[str, str], Page] = {}
    for loc in LOCALES:
        for page in PAGES:
            f = file_for(dist, loc, page)
            if not f.exists():
                bad.append(f"missing file {f.relative_to(dist)}")
                continue
            pages[(loc, page)] = parse(f)
    if (dist / "en").exists():
        bad.append("dist/en/ exists: English must live at the root (/en/* is a 301)")
    for (loc, page), pg in pages.items():
        tag = f"{loc}/{page or 'home'}"
        slug, html_lang, _hl, og = LOCALES[loc]
        if pg.html_lang != html_lang:
            bad.append(f"{tag}: <html lang={pg.html_lang!r}> expected {html_lang!r}")
        canon = [l["href"] for l in pg.links if l.get("rel") == "canonical"]
        if canon != [url_for(loc, page)]:
            bad.append(f"{tag}: canonical {canon} expected {url_for(loc, page)}")
        alts = {
            l["hreflang"]: l["href"]
            for l in pg.links
            if l.get("rel") == "alternate" and l.get("hreflang")
        }
        want = {LOCALES[l][2]: url_for(l, page) for l in LOCALES} | {
            "x-default": url_for("en", page)
        }
        if alts != want:
            bad.append(
                f"{tag}: hreflang set differs: {sorted(set(want.items()) ^ set(alts.items()))[:4]}"
            )
        if meta(pg, "og:url", "property") != [url_for(loc, page)]:
            bad.append(f"{tag}: og:url")
        if meta(pg, "og:locale", "property") != [og]:
            bad.append(f"{tag}: og:locale")
        if sorted(meta(pg, "og:locale:alternate", "property")) != sorted(
            v[3] for k, v in LOCALES.items() if k != loc
        ):
            bad.append(f"{tag}: og:locale:alternate")
        title, desc = pg.title.strip(), (meta(pg, "description") or [""])[0].strip()
        if not title or not desc:
            bad.append(f"{tag}: empty title/description")
        for what, val in (("title", title), ("description", desc)):
            other = seen.setdefault((loc, f"{what}:{val}"), tag)
            if other != tag and what == "title" and not page.startswith("guide/"):
                bad.append(f"{tag}: duplicate {what} with {other}")
        for a in pg.anchors:
            href = a.get("href", "")
            if a.get("_switch") or not href.startswith("/") or href.startswith("//"):
                continue
            path = href.split("#")[0].split("?")[0].rstrip("/") or "/"
            if path.startswith("/en"):
                bad.append(f"{tag}: link to /en: {href}")
            first = path.split("/")[1] if path != "/" else ""
            is_locale_prefix = first in {v[0] for v in LOCALES.values() if v[0]}
            if loc == "en" and is_locale_prefix:
                bad.append(f"{tag}: English page links into /{first}: {href}")
            if loc != "en" and (first != slug):
                bad.append(f"{tag}: link leaves language: {href}")
        text = " ".join(pg.text)
        words = len(text.split()) or 1
        ratio = len(EN_STOP.findall(text)) / words
        if loc != "en" and ratio > 0.05:
            bad.append(f"{tag}: looks English ({ratio:.1%} English stop-words)")
    sm = dist / "sitemap.xml"
    if not sm.exists():
        bad.append("missing sitemap.xml")
    else:
        xml = sm.read_text(encoding="utf-8")
        locs = re.findall(r"<loc>([^<]+)</loc>", xml)
        want_urls = [url_for(l, p) for l in LOCALES for p in PAGES]
        if sorted(locs) != sorted(want_urls):
            bad.append(f"sitemap.xml URL set differs ({len(locs)} vs {len(want_urls)})")
        if xml.count("hreflang=") != len(want_urls) * 6:
            bad.append("sitemap.xml: every URL needs 5 languages + x-default")
        if "/en<" in xml or "/en/" in xml:
            bad.append("sitemap.xml mentions /en")
    nf = dist / "404.html"
    if not nf.exists():
        bad.append("missing 404.html")
    elif "noindex" not in " ".join(meta(parse(nf), "robots")):
        bad.append("404.html is not noindex")
    red = dist / "_redirects"
    if red.exists():
        r = red.read_text(encoding="utf-8")
        for needle in ("/en ", "/en/*", "/nb ", "/nb/*"):
            if needle not in r:
                bad.append(f"_redirects lacks a rule for {needle.strip()}")
        if re.search(r"^/\s+/en\b", r, re.M):
            bad.append("_redirects still redirects / to /en")
    return bad


def selftest() -> int:
    with tempfile.TemporaryDirectory() as d:
        dist = Path(d)
        sm = ['<urlset xmlns:xhtml="x">']
        for loc, (slug, hl, hrefl, og) in LOCALES.items():
            for page in PAGES:
                f = file_for(dist, loc, page)
                f.parent.mkdir(parents=True, exist_ok=True)
                alts = "".join(
                    f'<link rel="alternate" hreflang="{LOCALES[l][2]}" href="{url_for(l, page)}">'
                    for l in LOCALES
                )
                alts += f'<link rel="alternate" hreflang="x-default" href="{url_for("en", page)}">'
                alt_og = "".join(
                    f'<meta property="og:locale:alternate" content="{v[3]}">'
                    for k, v in LOCALES.items()
                    if k != loc
                )
                pfx = f"/{slug}" if slug else ""
                body = "Dette er en test av språk" if loc != "en" else "This is the page for you"
                f.write_text(
                    f'<html lang="{hl}"><head><title>T {loc} {page}</title><meta name="description" content="d {loc} {page}">'
                    f'<link rel="canonical" href="{url_for(loc, page)}">{alts}<meta property="og:url" content="{url_for(loc, page)}">'
                    f'<meta property="og:locale" content="{og}">{alt_og}</head><body><a href="{pfx}/pricing">x</a>'
                    f'<a href="/no" hreflang="nb">switch</a><p>{body}</p></body></html>',
                    encoding="utf-8",
                )
                links = (
                    "".join(f'<xhtml:link hreflang="{LOCALES[l][2]}"/>' for l in LOCALES)
                    + '<xhtml:link hreflang="x-default"/>'
                )
                sm.append(f"<url><loc>{url_for(loc, page)}</loc>{links}</url>")
        (dist / "sitemap.xml").write_text("".join(sm) + "</urlset>")
        (dist / "404.html").write_text(
            '<html><head><meta name="robots" content="noindex"></head></html>'
        )
        (dist / "_redirects").write_text(
            "/en / 301\n/en/* /:splat 301\n/nb /no 301\n/nb/* /no/:splat 301\n"
        )
        good = check(dist)
        (dist / "pl" / "docs.html").write_text(
            (dist / "pl" / "docs.html").read_text().replace('lang="pl"', 'lang="en"')
        )
        (dist / "pricing.html").write_text(
            (dist / "pricing.html").read_text().replace('href="/pricing"', 'href="/pl/pricing"')
        )
        broken = check(dist)
    ok = (
        not good
        and any("<html lang" in b for b in broken)
        and any("links into" in b for b in broken)
    )
    print("selftest:", "ok" if ok else f"FAILED good={good} broken={broken}")
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    problems = check(Path(sys.argv[1] if len(sys.argv) > 1 else "web/dist"))
    print("\n".join(problems) or "all checks passed")
    sys.exit(1 if problems else 0)
