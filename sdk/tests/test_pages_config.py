"""Cloudflare static-asset config (Workers static assets, also valid on Pages) stays consistent."""

import base64
import hashlib
import json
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


def test_404_page_is_generated_and_no_catch_all_rule() -> None:
    # dist/404.html comes from scripts/prerender.mjs, so it is never hand-written in public/.
    assert not (WEB / "public" / "404.html").exists()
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


def test_wrangler_config_serves_built_spa() -> None:
    text = (WEB / "wrangler.jsonc").read_text(encoding="utf-8")
    text = "\n".join(line for line in text.splitlines() if not line.strip().startswith("//"))
    config = json.loads(text)
    assert config["name"] == "merqli"
    assert config["workers_dev"] is True
    assert config["assets"] == {
        "directory": "./dist",
        "not_found_handling": "404-page",
        "html_handling": "drop-trailing-slash",
    }
    assert config["routes"] == [
        {"pattern": "merqli.com", "custom_domain": True},
        {"pattern": "www.merqli.com", "custom_domain": True},
    ]
    assert "main" not in config  # a Worker script would bypass _headers/_redirects
    assert "run_worker_first" not in config["assets"]
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", config["compatibility_date"])


def test_noindex_on_cloudflare_hosts() -> None:
    headers = (WEB / "public" / "_headers").read_text(encoding="utf-8")
    for host in ("https://:name.:subdomain.workers.dev/*", "https://:project.pages.dev/*"):
        assert f"{host}\n  X-Robots-Tag: noindex" in headers
