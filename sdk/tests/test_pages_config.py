"""Cloudflare Pages config stays consistent with the built page."""

import base64
import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"


def test_csp_hash_matches_inline_theme_script() -> None:
    html = (WEB / "index.html").read_text(encoding="utf-8")
    scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
    assert len(scripts) == 1, "CSP allows exactly one inline script"
    digest = base64.b64encode(hashlib.sha256(scripts[0].encode()).digest()).decode()
    headers = (WEB / "public" / "_headers").read_text(encoding="utf-8")
    assert f"'sha256-{digest}'" in headers


def test_headers_file_limits() -> None:
    lines = (WEB / "public" / "_headers").read_text(encoding="utf-8").splitlines()
    assert all(len(line) <= 2000 for line in lines)
    rules = [line for line in lines if line and not line[0].isspace() and line[0] != "#"]
    assert len(rules) <= 100
    assert "frame-ancestors 'none'" in "\n".join(lines)


def test_no_top_level_404_and_no_catch_all_rule() -> None:
    assert not (WEB / "public" / "404.html").exists()  # would disable the SPA fallback
    rules = [
        line.split()
        for line in (WEB / "public" / "_redirects").read_text().splitlines()
        if line.strip() and not line.startswith("#")
    ]
    assert all(rule[0] != "/*" for rule in rules)


def test_node_version_pinned() -> None:
    assert (ROOT / ".node-version").read_text().strip() == (
        WEB / ".node-version"
    ).read_text().strip()
