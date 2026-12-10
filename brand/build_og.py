#!/usr/bin/env python3
# ruff: noqa: E501
"""Render the social share images, one set per language, from locales/<lang>.json.

Texts come from `og.headline` and `og.sub`; the wordmark is brand/logo-horizontal.svg (never
redrawn). Output goes to web/public/og/<kind>-<lang>.png:

    og      1200 x 630    Facebook, LinkedIn, WhatsApp, Slack, Discord, Bluesky, Telegram, iMessage
    x       1200 x 675    X / Twitter large card (16:9)
    square  1080 x 1080   Instagram and Threads feed, Facebook feed
    story   1080 x 1920   Instagram / Facebook / WhatsApp stories (text kept inside the safe zone)

Usage:
    pip install playwright && playwright install chromium
    python brand/build_og.py
"""

from __future__ import annotations

import base64
import html
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "web" / "public" / "og"
LANGS = ("en", "no", "pl", "sv", "de")
TEAL, INK, PAPER, MUTED, LINE = "#0F766E", "#14161A", "#F7F4EE", "#565B64", "#E2DDD1"
PROVIDERS = "Stripe · Polar · Paddle · Dodo Payments · Freemius"

# kind -> (width, height, headline px, sub px, top safe px, bottom safe px, logo width px)
SIZES: dict[str, tuple[int, int, int, int, int, int, int]] = {
    "og": (1200, 630, 68, 28, 64, 64, 168),
    "x": (1200, 675, 70, 29, 72, 72, 168),
    "square": (1080, 1080, 84, 32, 88, 88, 190),
    "story": (1080, 1920, 96, 38, 250, 340, 220),
}


def page(lang: str, kind: str, logo: str, texts: dict[str, str]) -> str:
    w, h, hs, ss, top, bottom, lw = SIZES[kind]
    side = 72 if kind in ("og", "x") else 88
    return f"""<html lang="{lang}"><body style="margin:0;width:{w}px;height:{h}px;background:{PAPER};
color:{INK};font-family:'Inter Display','Inter',sans-serif;position:relative;overflow:hidden">
<div style="position:absolute;left:{side}px;right:{side}px;top:{top}px;bottom:{bottom}px;
display:flex;flex-direction:column;justify-content:space-between">
<img src="{logo}" width="{lw}" style="display:block">
<div>
<div style="width:72px;height:6px;background:{TEAL};border-radius:3px;margin-bottom:{round(hs * 0.45)}px"></div>
<div style="font-size:{hs}px;font-weight:650;line-height:1.1;letter-spacing:-0.025em">{html.escape(texts["og.headline"])}</div>
<div style="font-size:{ss}px;line-height:1.4;color:{MUTED};margin-top:{round(ss * 0.8)}px;max-width:{w - 2 * side - 40}px">{html.escape(texts["og.sub"])}</div>
</div>
<div style="display:flex;justify-content:space-between;align-items:baseline;border-top:1px solid {LINE};
padding-top:{round(ss * 0.7)}px;font-size:{round(ss * 0.8)}px;color:{MUTED}">
<span>{PROVIDERS}</span><strong style="color:{TEAL}">merqli.com</strong></div>
</div></body></html>"""


def main() -> None:
    logo_svg = (ROOT / "brand" / "logo-horizontal.svg").read_bytes()
    logo = "data:image/svg+xml;base64," + base64.b64encode(logo_svg).decode()
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for lang in LANGS:
            texts = json.loads((ROOT / "locales" / f"{lang}.json").read_text(encoding="utf-8"))
            for kind, (w, h, *_rest) in SIZES.items():
                pg = browser.new_page(viewport={"width": w, "height": h})
                pg.set_content(page(lang, kind, logo, texts))
                pg.screenshot(path=str(OUT / f"{kind}-{lang}.png"), type="png")
                pg.close()
        browser.close()
    print(f"wrote {len(LANGS) * len(SIZES)} images to {OUT}")


if __name__ == "__main__":
    main()
