"""Minimal HTML reading with the standard library only (no headless browser, Worker-friendly)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urljoin

_SKIP = frozenset({"script", "style", "noscript", "template", "svg", "head"})
_VOID = frozenset({"br", "img", "input", "meta", "link", "hr", "source", "area", "base", "col"})
_WS = re.compile(r"\s+")


@dataclass
class Link:
    href: str
    text: str


@dataclass
class Page:
    url: str
    title: str = ""
    description: str = ""
    lang: str = ""
    text: str = ""
    links: list[Link] = field(default_factory=list)
    mailtos: list[str] = field(default_factory=list)
    tels: list[str] = field(default_factory=list)
    forms: int = 0
    has_password_input: bool = False
    script_count: int = 0
    redirect_meta: str = ""

    @property
    def is_spa_shell(self) -> bool:
        """Almost no readable text but scripts: the content is rendered by JavaScript."""
        return len(self.text) < 80 and self.script_count >= 1


class _Reader(HTMLParser):
    def __init__(self, url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.page = Page(url=url)
        self._skip_depth = 0
        self._in_title = False
        self._chunks: list[str] = []
        self._link_href: str | None = None
        self._link_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k.lower(): (v or "") for k, v in attrs}
        page = self.page
        if tag == "html" and a.get("lang"):
            page.lang = a["lang"].split("-")[0].lower()
        elif tag == "title":
            self._in_title = True
        elif tag == "meta":
            name = a.get("name", "").lower()
            if name == "description":
                page.description = _WS.sub(" ", a.get("content", "")).strip()
            elif a.get("http-equiv", "").lower() == "refresh":
                page.redirect_meta = a.get("content", "")
        elif tag == "script":
            page.script_count += 1
        elif tag == "form":
            page.forms += 1
        elif tag == "input" and a.get("type", "").lower() == "password":
            page.has_password_input = True
        elif tag == "a" and a.get("href"):
            self._link_href = a["href"].strip()
            self._link_text = []
            href = self._link_href
            lower = href.lower()
            if lower.startswith("mailto:"):
                address = href[7:].split("?")[0].strip()
                if address:
                    page.mailtos.append(address)
            elif lower.startswith("tel:"):
                page.tels.append(href[4:].strip())
        if tag in _SKIP and tag not in _VOID:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "a" and self._link_href is not None:
            text = _WS.sub(" ", " ".join(self._link_text)).strip()
            self.page.links.append(Link(self._link_href, text))
            self._link_href = None
        if tag in _SKIP and tag not in _VOID and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.page.title += data
            return
        if self._skip_depth:
            return
        self._chunks.append(data)
        if self._link_href is not None:
            self._link_text.append(data)


def parse_page(url: str, html: str) -> Page:
    reader = _Reader(url)
    reader.feed(html)
    reader.close()
    page = reader.page
    page.title = _WS.sub(" ", page.title).strip()
    page.text = _WS.sub(" ", " ".join(reader._chunks)).strip()
    return page


def internal_links(page: Page, base: str) -> list[tuple[str, str]]:
    """``(absolute_url, text)`` for http(s) links, fragments dropped, order kept, unique."""
    seen: set[str] = set()
    out: list[tuple[str, str]] = []
    for link in page.links:
        href = link.href
        if href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        absolute = urljoin(base, href).split("#")[0]
        if absolute.startswith(("http://", "https://")) and absolute not in seen:
            seen.add(absolute)
            out.append((absolute, link.text))
    return out
