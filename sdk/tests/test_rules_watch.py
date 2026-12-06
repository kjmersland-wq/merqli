"""Provider rules watcher: no network and no sockets (see the guard fixture below)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import socket
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "provider_rules_watch", ROOT / "scripts" / "provider_rules_watch.py"
)
assert _spec and _spec.loader
watch = importlib.util.module_from_spec(_spec)
sys.modules["provider_rules_watch"] = watch
_spec.loader.exec_module(watch)

YAML_PATH = ROOT / "sdk" / "merqli" / "match" / "data" / "providers.yaml"
RAW = yaml.safe_load(YAML_PATH.read_text("utf-8"))


@pytest.fixture(autouse=True)
def no_real_sockets(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_a: object, **_k: object) -> None:
        raise AssertionError("a test opened a real socket")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def test_guard_blocks_real_sockets() -> None:
    fetcher = watch.PoliteFetcher(sleep=lambda _s: None)  # default client: would hit the network
    with pytest.raises(AssertionError, match="real socket"):
        fetcher.get("https://example.com/")


# ------------------------------------------------------------------ collecting URLs


def _expected_urls() -> set[str]:
    """An independent walk that names every field the spec lists, one by one."""
    found: set[str] = set()

    def add(value: object) -> None:
        for item in value if isinstance(value, list) else [value]:
            if isinstance(item, str) and item.startswith("http"):
                found.add(item)

    for body in RAW["providers"].values():
        for key in (
            "fees_source",
            "entity_source",
            "products_source",
            "site_source",
            "role_source",
        ):
            add(body.get(key))
        add((body.get("countries") or {}).get("source"))
        add(body.get("extra_sources"))
        add((body.get("connect") or {}).get("sources"))
        add((body.get("payout") or {}).get("source"))
        for override in (body.get("entity_overrides") or {}).values():
            add(override.get("source"))
    for body in (RAW.get("excluded") or {}).values():
        add(body.get("source"))
    for body in (RAW.get("tax_context") or {}).values():
        add(body.get("source"))
    return found


def test_collector_finds_every_source_url_in_the_real_yaml() -> None:
    sources, names = watch.collect_urls(RAW)
    assert set(sources) == _expected_urls()
    assert len(sources) > 60
    assert "check" not in sources and not any(not u.startswith("http") for u in sources)
    assert all(s.users for s in sources.values())
    assert set(names) >= {"dodo", "mollie", "lemon_squeezy", "tax_context"}


def test_collector_maps_urls_to_providers_and_fields() -> None:
    sources, _ = watch.collect_urls(RAW)
    dodo_fees = sources["https://dodopayments.com/pricing"]
    assert dodo_fees.users["dodo"] == {"fees_source"}
    oss = sources["https://vat-one-stop-shop.ec.europa.eu/one-stop-shop_en"]
    assert set(oss.users) == {"tax_context"}
    assert {"tax_context.eu_oss.source", "tax_context.eu_distance_threshold.source"} <= oss.users[
        "tax_context"
    ]
    gumroad = sources["https://gumroad.com/help/article/13-getting-paid"]
    assert {"countries.source", "payout.source"} <= gumroad.users["gumroad"]


# ------------------------------------------------------------------ normalizing

PAGE = """<html><head><title>x</title><script>var nonce="abc123";</script></head><body>
<nav>Home Pricing Docs</nav><div class="cookie-banner">We use cookies</div>
<main><h1>Fees</h1><p>We charge 5% + 50c per sale.   Payouts every   week.</p>
<ul><li>Refunds within 14 days</li><li>Chargebacks are handled by us</li></ul>
<p>{filler}</p></main><footer>© 2025 Example Inc.</footer></body></html>"""
FILLER = "Detailed terms and conditions apply to every order placed through the platform. " * 4


def lines(html: str, patterns: list[Any] | None = None) -> list[str]:
    pats = (
        patterns
        if patterns is not None
        else watch.compile_patterns(
            yaml.safe_load(watch.RULES_FILE.read_text("utf-8")), "example.com"
        )
    )
    return watch.extract_text(html, "text/html", pats)


def test_normalizer_prefers_main_and_drops_noise() -> None:
    out = "\n".join(lines(PAGE.format(filler=FILLER)))
    assert "We charge 5% + 50c per sale. Payouts every week." in out
    for noise in ("Home Pricing", "We use cookies", "Example Inc", "abc123"):
        assert noise not in out


def test_normalizer_is_stable_across_whitespace_years_and_nonces() -> None:
    a = PAGE.format(filler=FILLER)
    b = (
        a.replace("© 2025", "© 2027")
        .replace("abc123", "zzz999")
        .replace("<p>", "\n\n  <p>")
        .replace("charge", "charge   ")
    )
    assert watch.text_hash(lines(a)) == watch.text_hash(lines(b))


def test_ignore_patterns_remove_rotating_values_inside_content() -> None:
    page = PAGE.format(filler=FILLER + " Updated 2026-12-01T10:20:30Z ref " + "a" * 40)
    other = PAGE.format(filler=FILLER + " Updated 2027-01-02T11:22:33Z ref " + "b" * 40)
    assert watch.text_hash(lines(page)) == watch.text_hash(lines(other))


def test_hash_changes_when_the_text_really_changes() -> None:
    before = lines(PAGE.format(filler=FILLER))
    after = lines(PAGE.format(filler=FILLER).replace("5% + 50c", "6% + 50c"))
    assert watch.text_hash(before) != watch.text_hash(after)


def test_markdown_is_taken_as_served() -> None:
    out = watch.extract_text("# Fees\n\n\n5% per sale  \n", "text/markdown; charset=utf-8", [])
    assert out == ["# Fees", "5% per sale"]


def test_diff_excerpt_is_capped_and_ignores_unchanged_lines() -> None:
    old = [f"line {i}" for i in range(500)]
    new = [f"changed {i}" for i in range(500)]
    excerpt = watch.diff_excerpt(old, new)
    assert len(excerpt.splitlines()) <= watch.DIFF_MAX_LINES + 1
    assert len(excerpt) <= watch.DIFF_MAX_CHARS + 40
    assert "truncated" in excerpt
    small = watch.diff_excerpt(["a", "b", "c"], ["a", "B", "c"])
    assert "-b" in small and "+B" in small


# ------------------------------------------------------------------ running


def make_sources() -> dict[str, Any]:
    src = watch.Source("https://docs.example.com/a")
    src.users = {"dodo": {"fees_source"}, "paddle": {"role_source"}}
    other = watch.Source("https://docs.example.com/b")
    other.users = {"dodo": {"countries.source"}}
    return {src.url: src, other.url: other}


def page(text: str) -> watch.Fetched:
    return watch.Fetched(PAGE.format(filler=text), "text/html")


def test_first_run_creates_baselines_silently(tmp_path: Path) -> None:
    sources = make_sources()
    report = watch.run_watch(sources, lambda _u: page(FILLER), tmp_path, {}, "2026-12-07T05:00:00Z")
    assert report.changed == {} and report.failed == {}
    assert report.baselines == 3  # a, plus b, counted per owner
    watch.write_snapshots(report, tmp_path)
    index = json.loads((tmp_path / "dodo" / "index.json").read_text())
    entry = index["https://docs.example.com/a"]
    assert set(entry) >= {"sha256", "fetched_at", "text_file", "consecutive_failures", "last_error"}
    key = hashlib.sha1(b"https://docs.example.com/a").hexdigest()[:12]
    assert entry["text_file"] == f"{key}.txt" and (tmp_path / "dodo" / f"{key}.txt").exists()
    assert (tmp_path / "paddle" / "index.json").exists()


def test_second_run_without_changes_writes_nothing_new(tmp_path: Path) -> None:
    sources = make_sources()
    fetch = lambda _u: page(FILLER)  # noqa: E731
    watch.write_snapshots(watch.run_watch(sources, fetch, tmp_path, {}, "t1"), tmp_path)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    report = watch.run_watch(sources, fetch, tmp_path, {}, "t2")
    watch.write_snapshots(report, tmp_path)
    assert report.changed == {}
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before


def test_changed_page_is_reported_per_provider_with_fields_and_diff(tmp_path: Path) -> None:
    sources = make_sources()
    watch.write_snapshots(
        watch.run_watch(sources, lambda _u: page(FILLER), tmp_path, {}, "t1"), tmp_path
    )
    changed = FILLER + " New surcharge of 2 percent applies from January."
    report = watch.run_watch(sources, lambda _u: page(changed), tmp_path, {}, "t2")
    assert set(report.changed) == {"dodo", "paddle"}
    first = report.changed["paddle"][0]
    assert first.fields == ["role_source"]
    assert "New surcharge of 2 percent" in first.diff


def test_thin_pages_are_unwatchable_and_never_hashed(tmp_path: Path) -> None:
    sources = make_sources()
    shell = watch.Fetched("<html><body><div id='root'></div></body></html>", "text/html")
    report = watch.run_watch(sources, lambda _u: shell, tmp_path, {}, "t1")
    assert sorted(report.unwatchable) == sorted(sources)
    watch.write_snapshots(report, tmp_path)
    entry = json.loads((tmp_path / "dodo" / "index.json").read_text())["https://docs.example.com/a"]
    assert entry["sha256"] is None and entry["text_file"] is None and entry["unwatchable"] is True
    assert report.changed == {}


# ------------------------------------------------------------------ GitHub


class FakeGitHub:
    """A tiny GitHub issues API behind httpx.MockTransport."""

    def __init__(self) -> None:
        self.issues: list[dict[str, Any]] = []
        self.labels: set[str] = set()
        self.calls: list[tuple[str, str]] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        path, method = request.url.path, request.method
        self.calls.append((method, path))
        assert request.headers["authorization"] == "Bearer tok"
        body = json.loads(request.content) if request.content else {}
        if path.endswith("/labels/provider-rules"):
            return httpx.Response(200 if "provider-rules" in self.labels else 404, json={})
        if path.endswith("/labels") and method == "POST":
            self.labels.add(body["name"])
            return httpx.Response(201, json=body)
        if path.endswith("/issues") and method == "GET":
            open_ = [i for i in self.issues if i["state"] == "open"]
            return httpx.Response(200, json=open_)
        if path.endswith("/issues") and method == "POST":
            issue = {"number": len(self.issues) + 1, "state": "open", "comments": [], **body}
            self.issues.append(issue)
            return httpx.Response(201, json=issue)
        number = int(
            path.rsplit("/", 2)[-2] if path.endswith("/comments") else path.rsplit("/", 1)[-1]
        )
        issue = self.issues[number - 1]
        if path.endswith("/comments"):
            issue["comments"].append(body["body"])
        else:
            issue.update(body)
        return httpx.Response(200, json=issue)

    def client(self) -> watch.GitHub:
        return watch.GitHub(httpx.Client(transport=httpx.MockTransport(self.handler)), "o/r", "tok")


def change(url: str = "https://docs.example.com/a") -> Any:
    return watch.Change(url, ["fees_source"], "-old\n+new")


def test_label_is_created_when_missing_and_issue_has_marker_checklist_and_source() -> None:
    fake = FakeGitHub()
    gh = fake.client()
    gh.ensure_label()
    assert "provider-rules" in fake.labels
    watch.sync_change_issue(gh, "dodo", "Dodo Payments", [change()])
    issue = fake.issues[0]
    assert issue["title"] == "[provider-rules] Dodo Payments: pages changed"
    assert issue["labels"] == ["provider-rules"]
    assert "<!-- merqli-rules-watch:provider=dodo -->" in issue["body"]
    assert "https://docs.example.com/a" in issue["body"] and "`fees_source`" in issue["body"]
    for item in (
        "Review the change",
        "Update `providers.yaml`",
        "Bump `verified_at`",
        "Close this issue",
    ):
        assert f"- [ ] {item}" in issue["body"]


def test_existing_issue_is_found_by_marker_updated_and_commented_never_closed() -> None:
    fake = FakeGitHub()
    gh = fake.client()
    watch.sync_change_issue(gh, "dodo", "Dodo Payments", [change()])
    watch.sync_change_issue(gh, "dodo", "Dodo Payments", [change("https://docs.example.com/b")])
    assert len(fake.issues) == 1
    issue = fake.issues[0]
    assert "https://docs.example.com/b" in issue["body"]
    assert len(issue["comments"]) == 1 and issue["state"] == "open"
    watch.sync_change_issue(gh, "paddle", "Paddle", [change()])  # another provider: its own issue
    assert len(fake.issues) == 2


def test_failure_counter_opens_unreachable_issue_at_two_and_recovery_closes_it(
    tmp_path: Path,
) -> None:
    sources = make_sources()

    def down(_u: str) -> watch.Fetched:
        raise watch.FetchError("http_404")

    fake = FakeGitHub()
    gh = fake.client()
    names = {"dodo": "Dodo Payments", "paddle": "Paddle"}
    run1 = watch.run_watch(sources, down, tmp_path, {}, "t1")
    watch.sync_issues(gh, run1, names, sources)
    assert fake.issues == []  # one failure is not enough
    watch.write_snapshots(run1, tmp_path)
    run2 = watch.run_watch(sources, down, tmp_path, {}, "t2")
    watch.sync_issues(gh, run2, names, sources)
    titles = sorted(i["title"] for i in fake.issues)
    assert titles == [
        "[provider-rules] Dodo Payments: source unreachable",
        "[provider-rules] Paddle: source unreachable",
    ]
    assert "http_404" in fake.issues[0]["body"] and "2 runs in a row" in fake.issues[0]["body"]
    watch.write_snapshots(run2, tmp_path)
    run3 = watch.run_watch(sources, lambda _u: page(FILLER), tmp_path, {}, "t3")
    watch.sync_issues(gh, run3, names, sources)
    assert [i["state"] for i in fake.issues] == ["closed", "closed"]
    assert all(i["comments"] for i in fake.issues)


def test_change_issues_are_never_auto_closed(tmp_path: Path) -> None:
    sources = make_sources()
    fake = FakeGitHub()
    gh = fake.client()
    watch.write_snapshots(
        watch.run_watch(sources, lambda _u: page(FILLER), tmp_path, {}, "t1"), tmp_path
    )
    changed = watch.run_watch(
        sources, lambda _u: page(FILLER + " More text now."), tmp_path, {}, "t2"
    )
    watch.sync_issues(gh, changed, {"dodo": "Dodo", "paddle": "Paddle"}, sources)
    watch.write_snapshots(changed, tmp_path)
    quiet = watch.run_watch(
        sources, lambda _u: page(FILLER + " More text now."), tmp_path, {}, "t3"
    )
    watch.sync_issues(gh, quiet, {"dodo": "Dodo", "paddle": "Paddle"}, sources)
    assert [i["state"] for i in fake.issues] == ["open", "open"]


def test_first_run_makes_no_issue_calls(tmp_path: Path) -> None:
    sources = make_sources()
    fake = FakeGitHub()
    run = watch.run_watch(sources, lambda _u: page(FILLER), tmp_path, {}, "t1")
    watch.sync_issues(fake.client(), run, {}, sources)
    assert fake.issues == []
    assert not [c for c in fake.calls if c[0] in ("POST", "PATCH") and not c[1].endswith("/labels")]


# ------------------------------------------------------------------ fetching


class Clock:
    def __init__(self) -> None:
        self.now = 100.0
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def time(self) -> float:
        return self.now


def fetcher(handler: Any, clock: Clock, rules: dict[str, Any] | None = None) -> Any:
    client = httpx.Client(
        transport=httpx.MockTransport(handler),
        headers={"User-Agent": watch.USER_AGENT},
        follow_redirects=True,
        max_redirects=watch.MAX_REDIRECTS,
    )
    return watch.PoliteFetcher(client, clock.sleep, clock.time, rules)


def test_user_agent_cookies_and_per_host_rate_limit() -> None:
    clock, seen = Clock(), []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200, text="hello", headers={"content-type": "text/html", "set-cookie": "a=b"}
        )

    f = fetcher(handler, clock)
    f.get("https://one.example/a")
    f.get("https://one.example/b")
    f.get("https://two.example/a")
    assert all(r.headers["user-agent"] == watch.USER_AGENT for r in seen)
    assert all("cookie" not in r.headers for r in seen)  # nothing carried between requests
    assert clock.sleeps == [pytest.approx(1.0)]  # only the second request to the same host waited


def test_retries_twice_with_backoff_and_honors_retry_after() -> None:
    clock, attempts = Clock(), []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        if len(attempts) < 3:
            return httpx.Response(429, headers={"retry-after": "7"})
        return httpx.Response(200, text="ok", headers={"content-type": "text/plain"})

    f = fetcher(handler, clock)
    assert f.get("https://one.example/").body == "ok"
    assert len(attempts) == 3 and 7.0 in clock.sleeps


def test_gives_up_after_two_retries_and_reports_the_status() -> None:
    clock = Clock()
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(503)

    with pytest.raises(watch.FetchError) as err:
        fetcher(handler, clock).get("https://one.example/")
    assert err.value.code == "http_503" and len(calls) == 3
    with pytest.raises(watch.FetchError) as gone:
        fetcher(lambda r: httpx.Response(404), clock).get("https://one.example/x")
    assert gone.value.code == "http_404"


def test_size_cap_and_redirect_cap() -> None:
    clock = Clock()
    big = fetcher(lambda r: httpx.Response(200, content=b"x" * (watch.MAX_BYTES + 1)), clock)
    with pytest.raises(watch.FetchError) as too_big:
        big.get("https://one.example/")
    assert too_big.value.code == "too_large"
    loop = fetcher(lambda r: httpx.Response(302, headers={"location": "/again"}), clock)
    with pytest.raises(watch.FetchError) as redirects:
        loop.get("https://one.example/")
    assert redirects.value.code == "too_many_redirects"


def test_markdown_preference_per_host_with_fallback() -> None:
    clock, urls = Clock(), []
    rules = {"hosts": {"docs.example.com": {"markdown": True}}}

    def handler(request: httpx.Request) -> httpx.Response:
        urls.append(str(request.url))
        if str(request.url).endswith(".md"):
            return httpx.Response(200, text="# Fees", headers={"content-type": "text/markdown"})
        return httpx.Response(200, text="<p>x</p>", headers={"content-type": "text/html"})

    f = fetcher(handler, clock, rules)
    assert f("https://docs.example.com/fees").content_type == "text/markdown"
    assert urls == ["https://docs.example.com/fees.md"]
    assert f("https://other.example.com/fees").content_type == "text/html"  # no host rule
    missing = fetcher(
        lambda r: (
            httpx.Response(404)
            if str(r.url).endswith(".md")
            else httpx.Response(200, text="<p>page</p>", headers={"content-type": "text/html"})
        ),
        clock,
        rules,
    )
    assert missing("https://docs.example.com/fees").body == "<p>page</p>"


# ------------------------------------------------------------------ end to end, offline


def test_full_run_with_fixtures_never_touches_providers_yaml_or_other_paths(tmp_path: Path) -> None:
    before = YAML_PATH.read_bytes()
    sources, _ = watch.collect_urls(RAW)
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    for url in sources:
        (fixtures / f"{watch.url_key(url)}.html").write_text(PAGE.format(filler=FILLER + url))
    snaps = tmp_path / "snaps"
    assert watch.main(["--fixtures", str(fixtures), "--snapshots", str(snaps)]) == 0
    assert YAML_PATH.read_bytes() == before
    assert (snaps / "dodo" / "index.json").exists()
    written = {p.relative_to(tmp_path).parts[0] for p in tmp_path.rglob("*") if p.is_file()}
    assert written == {"fixtures", "snaps"}
    # A second run is quiet and a dry run writes nothing at all.
    stamp = {p: p.stat().st_mtime_ns for p in snaps.rglob("*") if p.is_file()}
    assert watch.main(["--fixtures", str(fixtures), "--snapshots", str(snaps)]) == 0
    assert {p: p.stat().st_mtime_ns for p in snaps.rglob("*") if p.is_file()} == stamp
    empty = tmp_path / "empty"
    assert watch.main(["--fixtures", str(fixtures), "--snapshots", str(empty), "--dry-run"]) == 0
    assert not empty.exists()
