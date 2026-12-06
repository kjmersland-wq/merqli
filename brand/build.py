#!/usr/bin/env python3
"""Regenerate every derived brand asset from the three source SVGs.

Sources (hand-maintained, never generated): icon-square.svg, icon-round.svg, icon-square-small.svg.
Derived: icon-mono.svg, favicon.svg, logo-horizontal*.svg (Inter SemiBold wordmark converted to
outline paths, so no font is needed at runtime), PNG/ICO exports, site.webmanifest, preview.png.

Usage:
    pip install fonttools uharfbuzz playwright && playwright install chromium
    python brand/build.py --font path/to/inter-latin-600-normal.woff --web web/public

The Inter font (SIL OFL 1.1, see Inter-OFL.txt) is only used to outline the wordmark.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import struct
from io import BytesIO
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from playwright.sync_api import sync_playwright

TEAL, INK, PAPER, WHITE = "#0F766E", "#14161A", "#F7F4EE", "#FFFFFF"
WORD = "merqli"
FONT_SIZE = 96  # in logo units (icon is 128 tall)
GAP = 26  # icon -> wordmark, in logo units

HERE = Path(__file__).resolve().parent


def read(name: str) -> str:
    return (HERE / name).read_text(encoding="utf-8")


def mark_parts(svg: str) -> str:
    """Everything inside <svg> except the background shape (rect/circle)."""
    inner = re.search(r"<svg[^>]*>(.*)</svg>", svg, re.S)
    assert inner
    body = re.sub(r"\s*<(rect|circle)\b[^>]*/>", "", inner.group(1), count=1)
    return body.strip("\n")


def num(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


# ---------------------------------------------------------------------------------------------
# Wordmark outlines
# ---------------------------------------------------------------------------------------------


def outline_wordmark(font_path: Path) -> tuple[str, float, float]:
    """Return (path d, ink_left, ink_right) for WORD in logo units, baseline y=0, x origin 0."""
    ttf = TTFont(str(font_path))
    ttf.flavor = None
    buf = BytesIO()
    ttf.save(buf)
    ttf = TTFont(BytesIO(buf.getvalue()))
    face = hb.Face(buf.getvalue())
    font = hb.Font(face)
    hbuf = hb.Buffer()
    hbuf.add_str(WORD)
    hbuf.guess_segment_properties()
    hb.shape(font, hbuf, {"kern": True, "liga": False})
    upem = ttf["head"].unitsPerEm
    scale = FONT_SIZE / upem
    glyphs = ttf.getGlyphSet()
    order = ttf.getGlyphOrder()
    x = 0.0
    parts: list[str] = []
    left = right = None
    for info, pos in zip(hbuf.glyph_infos, hbuf.glyph_positions, strict=True):
        name = order[info.codepoint]
        pen = SVGPathPen(glyphs, ntos=num)
        glyphs[name].draw(TransformPen(pen, (scale, 0, 0, -scale, x + pos.x_offset * scale, 0)))
        parts.append(pen.getCommands())
        bp = BoundsPen(glyphs)
        glyphs[name].draw(bp)
        if bp.bounds:
            gl = x + pos.x_offset * scale + bp.bounds[0] * scale
            gr = x + pos.x_offset * scale + bp.bounds[2] * scale
            left = gl if left is None else min(left, gl)
            right = gr if right is None else max(right, gr)
        x += pos.x_advance * scale
    assert left is not None and right is not None
    xheight = ttf["OS/2"].sxHeight * scale
    build_wordmark.xheight = xheight  # type: ignore[attr-defined]
    return " ".join(parts), left, right


def build_wordmark(font_path: Path) -> tuple[str, float, float]:
    return outline_wordmark(font_path)


def logo_svg(font_path: Path, fill: str, title: str) -> str:
    d, left, right = build_wordmark(font_path)
    xheight: float = build_wordmark.xheight  # type: ignore[attr-defined]
    baseline = 64 + xheight / 2  # x-height band centred on the icon's vertical centre
    dx = 128 + GAP - left
    width = 128 + GAP + (right - left)
    icon = read("icon-square.svg")
    bg = re.search(r"<(rect|circle)\b[^>]*/>", icon)
    assert bg
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {num(width)} 128" fill="none" '
        f'role="img" aria-label="{title}">\n'
        f"  <title>{title}</title>\n"
        f"  {bg.group(0)}\n"
        f"{mark_parts(icon)}\n"
        f'  <path fill="{fill}" transform="translate({num(dx)} {num(baseline)})" d="{d}"/>\n'
        f"</svg>\n"
    )


# ---------------------------------------------------------------------------------------------
# Derived SVGs
# ---------------------------------------------------------------------------------------------


def mono_svg() -> str:
    icon = read("icon-square.svg")
    knock = (
        mark_parts(icon)
        .replace('stroke="#FFFFFF"', 'stroke="#000"')
        .replace('fill="#FFFFFF"', 'fill="#000"')
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" fill="none" role="img" '
        'aria-label="Merqli">\n'
        "  <defs>\n"
        '    <mask id="merqli-m" maskUnits="userSpaceOnUse" x="0" y="0" width="128" height="128">\n'
        '      <rect width="128" height="128" fill="#fff"/>\n'
        f"{knock}\n"
        "    </mask>\n"
        "  </defs>\n"
        '  <rect width="128" height="128" rx="28.16" ry="28.16" fill="currentColor" '
        'mask="url(#merqli-m)"/>\n'
        "</svg>\n"
    )


def full_bleed(scale: float = 1.0) -> str:
    """Square tile with no rounded corners (the OS applies its own mask); mark scaled about
    its centre (the mark's bounding box is centred on 64,64)."""
    mark = mark_parts(read("icon-square.svg"))
    inner = (
        mark
        if scale == 1.0
        else f'<g transform="translate(64 64) scale({scale}) translate(-64 -64)">\n{mark}\n</g>'
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128" fill="none">\n'
        f'<rect width="128" height="128" fill="{TEAL}"/>\n{inner}\n</svg>'
    )


# ---------------------------------------------------------------------------------------------
# Rasterising with Chromium
# ---------------------------------------------------------------------------------------------


def data_url(svg: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def png_data_url(png: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(png).decode()


class Raster:
    def __init__(self, browser) -> None:  # type: ignore[no-untyped-def]
        self.browser = browser

    def svg(self, svg: str, w: int, h: int, bg: str | None = None) -> bytes:
        page = self.browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
        style = f"margin:0;background:{bg or 'transparent'}"
        page.set_content(
            f'<html><body style="{style}"><img src="{data_url(svg)}" width="{w}" height="{h}" '
            'style="display:block"></body></html>'
        )
        page.wait_for_function("document.images[0].complete")
        png = page.screenshot(
            omit_background=bg is None, clip={"x": 0, "y": 0, "width": w, "height": h}
        )
        page.close()
        return png

    def html(self, html: str, w: int, h: int) -> bytes:
        page = self.browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
        page.set_content(html)
        page.wait_for_function("[...document.images].every(i => i.complete)")
        png = page.screenshot(clip={"x": 0, "y": 0, "width": w, "height": h})
        page.close()
        return png


def make_ico(entries: list[tuple[int, bytes]]) -> bytes:
    """ICO with PNG-compressed images (one distinct image per size)."""
    header = struct.pack("<HHH", 0, 1, len(entries))
    offset = 6 + 16 * len(entries)
    directory, payload = b"", b""
    for size, png in entries:
        directory += struct.pack(
            "<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), offset + len(payload)
        )
        payload += png
    return header + directory + payload


# ---------------------------------------------------------------------------------------------


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--font", required=True, type=Path)
    ap.add_argument("--web", required=True, type=Path, help="web public/ directory")
    args = ap.parse_args()
    web: Path = args.web
    web.mkdir(parents=True, exist_ok=True)

    # SVGs ------------------------------------------------------------------------------------
    (HERE / "icon-mono.svg").write_text(mono_svg(), encoding="utf-8")
    (HERE / "favicon.svg").write_text(read("icon-square.svg"), encoding="utf-8")
    logo_light = logo_svg(args.font, INK, "Merqli")
    logo_dark = logo_svg(args.font, PAPER, "Merqli")
    (HERE / "logo-horizontal.svg").write_text(logo_light, encoding="utf-8")
    (HERE / "logo-horizontal-on-dark.svg").write_text(logo_dark, encoding="utf-8")

    square, small = read("icon-square.svg"), read("icon-square-small.svg")
    out: dict[str, bytes] = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        r = Raster(browser)
        out["favicon-16.png"] = r.svg(small, 16, 16)
        out["favicon-32.png"] = r.svg(square, 32, 32)
        out["favicon-48.png"] = r.svg(square, 48, 48)
        out["apple-touch-icon.png"] = r.svg(full_bleed(), 180, 180, bg=TEAL)
        out["android-chrome-192.png"] = r.svg(square, 192, 192)
        out["android-chrome-512.png"] = r.svg(square, 512, 512)
        out["maskable-512.png"] = r.svg(full_bleed(0.9), 512, 512, bg=TEAL)

        # og-image: horizontal logo centred on paper
        vb = re.search(r'viewBox="0 0 ([\d.]+) 128"', logo_light)
        assert vb
        lw = 640
        lh = round(lw * 128 / float(vb.group(1)))
        out["og-image.png"] = r.html(
            f'<html><body style="margin:0;width:1200px;height:630px;background:{PAPER};'
            'display:flex;align-items:center;justify-content:center">'
            f'<img src="{data_url(logo_light)}" width="{lw}" height="{lh}"></body></html>',
            1200,
            630,
        )

        # preview
        def panel(bg: str, fg: str, logo: str) -> str:
            sizes = "".join(
                f'<div style="text-align:center"><img src="{png_data_url(r.svg(square if s != 16 else small, s, s))}" '
                f'width="{s}" height="{s}" style="display:block"><div style="font:11px sans-serif;color:{fg};margin-top:6px">{s}px</div></div>'
                for s in (64, 32, 16)
            )
            zoom = "".join(
                f'<img src="{png_data_url(out[f"favicon-{s}.png"])}" width="{s * 6}" height="{s * 6}" '
                'style="image-rendering:pixelated;display:block">'
                for s in (16, 32)
            )
            return (
                f'<div style="background:{bg};padding:28px;width:600px;box-sizing:border-box">'
                f'<img src="{png_data_url(r.svg(square, 512, 512))}" width="512" height="512" style="display:block;margin:0 auto 20px">'
                f'<div style="display:flex;gap:28px;align-items:flex-end;margin-bottom:20px">{sizes}</div>'
                f'<div style="display:flex;gap:16px;align-items:flex-start;margin-bottom:20px">{zoom}</div>'
                f'<img src="{data_url(logo)}" height="56" style="display:block">'
                "</div>"
            )

        pv = (
            '<html><body style="margin:0;display:flex">'
            + panel(PAPER, INK, logo_light)
            + panel(INK, PAPER, logo_dark)
            + "</body></html>"
        )
        out["__preview.png"] = r.html(pv, 1200, 960)
        browser.close()

    # Files -----------------------------------------------------------------------------------
    ico = make_ico(
        [(16, out["favicon-16.png"]), (32, out["favicon-32.png"]), (48, out["favicon-48.png"])]
    )
    out.pop("favicon-48.png")
    manifest = {
        "name": "Merqli",
        "short_name": "Merqli",
        "start_url": "/",
        "display": "standalone",
        "theme_color": TEAL,
        "background_color": PAPER,
        "icons": [
            {"src": "/android-chrome-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "/android-chrome-512.png", "sizes": "512x512", "type": "image/png"},
            {
                "src": "/maskable-512.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
    }
    preview = out.pop("__preview.png")
    (HERE / "preview.png").write_bytes(preview)
    for name, data in out.items():
        (HERE / name).write_bytes(data)
    (HERE / "favicon.ico").write_bytes(ico)
    (HERE / "site.webmanifest").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # Copy web assets
    web_files = [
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
    for name in web_files:
        (web / name).write_bytes((HERE / name).read_bytes())
    print("built", len(web_files), "web assets; logo viewBox width", vb.group(1))


if __name__ == "__main__":
    main()
