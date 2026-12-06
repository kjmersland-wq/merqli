"""Weekly watcher for the pages that Merqli's provider rules depend on.

It collects every source URL in ``providers.yaml``, fetches each one politely, normalizes the text
and compares it with the committed snapshot in ``data/provider-snapshots/``. A changed page opens
(or updates) one GitHub issue per provider. It never edits ``providers.yaml``; a person reviews the
diff, updates the rules and bumps ``verified_at``.

    python scripts/provider_rules_watch.py --dry-run     # fetch, compare, print, write nothing
    python scripts/provider_rules_watch.py --fixtures DIR --dry-run   # fully offline
    python scripts/provider_rules_watch.py               # CI: write snapshots, open issues

``--fixtures DIR`` reads ``DIR/<sha1(url)[:12]>.html`` (or ``.md`` / ``.txt``) instead of the
network. Issues need ``GITHUB_TOKEN`` and ``GITHUB_REPOSITORY``; without them the run only
updates snapshots. See docs/WATCHER.md.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
import yaml

ROOT = Path(__file__).resolve().parents[1]
PROVIDERS_YAML = ROOT / "sdk" / "merqli" / "match" / "data" / "providers.yaml"
SNAPSHOT_DIR = ROOT / "data" / "provider-snapshots"
RULES_FILE = Path(__file__).with_name("watch_rules.yaml")

USER_AGENT = "Merqli-RulesWatch/1.0 (+https://github.com/kjmersland-wq/merqli)"
TIMEOUT_S = 20.0
RETRIES = 2
MAX_REDIRECTS = 5
MAX_BYTES = 3 * 1024 * 1024
MIN_INTERVAL_S = 1.0
MAX_RETRY_AFTER_S = 60.0
MIN_TEXT_CHARS = 200
DIFF_MAX_LINES = 60
DIFF_MAX_CHARS = 3000
UNREACHABLE_AFTER = 2
LABEL = "provider-rules"
TAX_CONTEXT_ID = "tax_context"

SKIP_TAGS = {
    "script",
    "style",
    "nav",
    "header",
    "footer",
    "aside",
    "form",
    "svg",
    "noscript",
    "template",
}
BLOCK_TAGS = {
    "p", "div", "li", "ul", "ol", "br", "tr", "table", "section", "pre", "blockquote",
    "h1", "h2", "h3", "h4", "h5", "h6", "dt", "dd", "hr", "article", "main",
}  # fmt: skip
VOID_TAGS = {"br", "hr", "img", "input", "meta", "link", "area", "base", "col", "source", "wbr"}
BANNER_WORDS = ("cookie", "consent", "gdpr")


# --------------------------------------------------------------------------- collecting URLs


@dataclass
class Source:
    url: str
    # provider id -> YAML field names that use this URL (indices removed)
    users: dict[str, set[str]] = field(default_factory=dict)


def _is_source_key(key: str) -> bool:
    return key == "source" or key.endswith("_source") or key in ("sources", "extra_sources")


def _walk(node: Any, path: str, out: list[tuple[str, str]]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            sub = f"{path}.{key}" if path else str(key)
            if _is_source_key(str(key)):
                for url in value if isinstance(value, list) else [value]:
                    if isinstance(url, str) and url.startswith(("http://", "https://")):
                        out.append((url, sub))
            else:
                _walk(value, sub, out)
    elif isinstance(node, list):
        for item in node:
            _walk(item, path, out)


def collect_urls(raw: dict[str, Any]) -> tuple[dict[str, Source], dict[str, str]]:
    """``({url: Source}, {id: name})`` from the parsed providers.yaml; ``check`` is skipped."""
    sources: dict[str, Source] = {}
    names: dict[str, str] = {}

    def add(owner: str, node: Any, prefix: str = "") -> None:
        found: list[tuple[str, str]] = []
        _walk(node, prefix, found)
        for url, where in found:
            sources.setdefault(url, Source(url)).users.setdefault(owner, set()).add(where)

    for pid, body in (raw.get("providers") or {}).items():
        names[pid] = str(body.get("name", pid))
        add(pid, body)
    for xid, body in (raw.get("excluded") or {}).items():
        names[xid] = str(body.get("name", xid))
        add(xid, body)
    if raw.get("tax_context"):
        names[TAX_CONTEXT_ID] = "Tax context"
        for key, body in raw["tax_context"].items():
            add(TAX_CONTEXT_ID, {"source": body.get("source")}, f"tax_context.{key}")
    return sources, names


# --------------------------------------------------------------------------- normalizing


class _TextExtractor(HTMLParser):
    """Collects visible text twice: everywhere, and inside ``<main>``/``<article>`` only."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.everywhere: list[str] = []
        self.primary: list[str] = []
        self._skip = 0
        self._stack: list[bool] = []  # one flag per open tag: did it start a skipped region
        self._primary_depth = 0
        self._primary_stack: list[bool] = []

    def _emit(self, text: str) -> None:
        self.everywhere.append(text)
        if self._primary_depth:
            self.primary.append(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in VOID_TAGS:
            if tag in BLOCK_TAGS and not self._skip:
                self._emit("\n")
            return
        attr = " ".join(v or "" for k, v in attrs if k in ("class", "id", "aria-label")).lower()
        skipped = tag in SKIP_TAGS or any(w in attr for w in BANNER_WORDS)
        self._stack.append(skipped)
        self._primary_stack.append(tag in ("main", "article"))
        if skipped:
            self._skip += 1
        if tag in ("main", "article") and not self._skip:
            self._primary_depth += 1
        if tag in BLOCK_TAGS and not self._skip:
            self._emit("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in VOID_TAGS or not self._stack:
            return
        skipped = self._stack.pop()
        primary = self._primary_stack.pop()
        if primary and self._primary_depth:
            self._primary_depth -= 1
        if skipped:
            self._skip -= 1
        if tag in BLOCK_TAGS and not self._skip:
            self._emit("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self._emit(data)


def compile_patterns(rules: dict[str, Any], host: str) -> list[re.Pattern[str]]:
    patterns = list(rules.get("ignore_patterns") or [])
    patterns += ((rules.get("hosts") or {}).get(host) or {}).get("ignore_patterns") or []
    return [re.compile(p) for p in patterns]


def normalize_lines(text: str, patterns: list[re.Pattern[str]]) -> list[str]:
    """Collapse whitespace, drop ignored noise, keep line structure, drop empty lines."""
    lines: list[str] = []
    for raw_line in text.splitlines():
        line = " ".join(raw_line.split())
        for pattern in patterns:
            line = " ".join(pattern.sub("", line).split())
        if line:
            lines.append(line)
    return lines


def extract_text(body: str, content_type: str, patterns: list[re.Pattern[str]]) -> list[str]:
    """Normalized lines from an HTML page, or from Markdown/plain text as served."""
    kind = content_type.lower()
    if "html" not in kind and ("markdown" in kind or "text/plain" in kind):
        return normalize_lines(body, patterns)
    parser = _TextExtractor()
    parser.feed(body)
    parser.close()
    primary = normalize_lines("".join(parser.primary), patterns)
    everywhere = normalize_lines("".join(parser.everywhere), patterns)
    # <main> wins only when it holds a real share of the page text (some sites wrap one widget).
    use_primary = sum(map(len, primary)) >= MIN_TEXT_CHARS
    return primary if use_primary else everywhere


def text_hash(lines: list[str]) -> str:
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def diff_excerpt(old: list[str], new: list[str]) -> str:
    """Unified diff of normalized lines, capped at about 60 lines / 3,000 characters."""
    diff = list(difflib.unified_diff(old, new, "previous", "current", lineterm="", n=1))
    note = ""
    if len(diff) > DIFF_MAX_LINES:
        diff, note = diff[:DIFF_MAX_LINES], "\n... (diff truncated)"
    text = "\n".join(diff)
    if len(text) > DIFF_MAX_CHARS:
        text, note = text[:DIFF_MAX_CHARS], "\n... (diff truncated)"
    return text + note


# --------------------------------------------------------------------------- fetching


class FetchError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class Fetched:
    body: str
    content_type: str


Fetch = Callable[[str], Fetched]


class PoliteFetcher:
    """One request a second per host, bounded retries, no cookies, size and redirect caps."""

    def __init__(
        self,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        rules: dict[str, Any] | None = None,
    ) -> None:
        self.client = client or httpx.Client(
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,text/markdown,text/plain;q=0.9",
            },
            timeout=TIMEOUT_S,
            follow_redirects=True,
            max_redirects=MAX_REDIRECTS,
        )
        self._sleep = sleep
        self._clock = clock
        self._last: dict[str, float] = {}
        self.rules = rules or {}

    def _throttle(self, host: str) -> None:
        wait = self._last.get(host, -MIN_INTERVAL_S) + MIN_INTERVAL_S - self._clock()
        if wait > 0:
            self._sleep(wait)
        self._last[host] = self._clock()

    def _once(self, url: str) -> Fetched:
        self._throttle(urlsplit(url).netloc)
        try:
            with self.client.stream("GET", url) as response:
                self.client.cookies.clear()
                if response.status_code in (429, 503):
                    raise _Retry(
                        f"http_{response.status_code}", response.headers.get("retry-after")
                    )
                if response.status_code >= 400:
                    raise FetchError(f"http_{response.status_code}")
                chunks: list[bytes] = []
                size = 0
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise FetchError("too_large")
                    chunks.append(chunk)
                encoding = response.encoding or "utf-8"
                return Fetched(
                    b"".join(chunks).decode(encoding, errors="replace"),
                    response.headers.get("content-type", ""),
                )
        except httpx.TooManyRedirects as exc:
            raise FetchError("too_many_redirects") from exc
        except httpx.TimeoutException as exc:
            raise _Retry("timeout", None) from exc
        except httpx.TransportError as exc:
            raise _Retry("network_error", None) from exc

    def get(self, url: str) -> Fetched:
        last = "unknown"
        for attempt in range(RETRIES + 1):
            try:
                return self._once(url)
            except _Retry as retry:
                last = retry.code
                if attempt == RETRIES:
                    break
                self._sleep(retry.delay(2.0 * (attempt + 1)))
        raise FetchError(last)

    def __call__(self, url: str) -> Fetched:
        host = urlsplit(url).netloc.split(":")[0]
        if ((self.rules.get("hosts") or {}).get(host) or {}).get("markdown") and not url.endswith(
            ".md"
        ):
            try:
                markdown = self.get(url.rstrip("/") + ".md")
                if "html" not in markdown.content_type.lower():
                    return markdown
            except FetchError:
                pass  # fall back to the page itself
        return self.get(url)


class _Retry(Exception):
    def __init__(self, code: str, retry_after: str | None) -> None:
        super().__init__(code)
        self.code = code
        self.retry_after = retry_after

    def delay(self, default: float) -> float:
        try:
            return min(float(self.retry_after), MAX_RETRY_AFTER_S) if self.retry_after else default
        except ValueError:
            return default


def url_key(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]


def fixture_fetcher(directory: Path) -> Fetch:
    def fetch(url: str) -> Fetched:
        for suffix, kind in (
            (".html", "text/html"),
            (".md", "text/markdown"),
            (".txt", "text/plain"),
        ):
            path = directory / f"{url_key(url)}{suffix}"
            if path.exists():
                return Fetched(path.read_text("utf-8"), kind)
        raise FetchError("fixture_missing")

    return fetch


# --------------------------------------------------------------------------- snapshots


@dataclass
class Entry:
    sha256: str | None = None
    fetched_at: str | None = None
    text_file: str | None = None
    consecutive_failures: int = 0
    last_error: str | None = None
    unwatchable: bool = False

    def to_json(self) -> dict[str, Any]:
        return {
            "sha256": self.sha256,
            "fetched_at": self.fetched_at,
            "text_file": self.text_file,
            "consecutive_failures": self.consecutive_failures,
            "last_error": self.last_error,
            "unwatchable": self.unwatchable,
        }


def load_index(directory: Path) -> dict[str, Entry]:
    path = directory / "index.json"
    if not path.exists():
        return {}
    return {url: Entry(**data) for url, data in json.loads(path.read_text("utf-8")).items()}


def read_text(directory: Path, entry: Entry) -> list[str]:
    if not entry.text_file:
        return []
    return (directory / entry.text_file).read_text("utf-8").splitlines()


@dataclass
class Change:
    url: str
    fields: list[str]
    diff: str


@dataclass
class Report:
    urls: int = 0
    changed: dict[str, list[Change]] = field(default_factory=dict)  # provider id -> changes
    failed: dict[str, list[tuple[str, int, str]]] = field(default_factory=dict)  # (url, n, error)
    unwatchable: list[str] = field(default_factory=list)
    baselines: int = 0
    pending: dict[str, dict[str, tuple[Entry, list[str] | None]]] = field(default_factory=dict)


def run_watch(
    sources: dict[str, Source],
    fetch: Fetch,
    snapshot_dir: Path,
    rules: dict[str, Any],
    now: str,
) -> Report:
    """Fetch and compare. Pure with respect to the disk: snapshots are returned in ``pending``."""
    report = Report(urls=len(sources))
    old_index = {
        owner: load_index(snapshot_dir / owner)
        for owner in {o for s in sources.values() for o in s.users}
    }
    for url, source in sorted(sources.items()):
        patterns = compile_patterns(rules, urlsplit(url).netloc.split(":")[0])
        lines: list[str] | None = None
        error: str | None = None
        try:
            fetched = fetch(url)
            lines = extract_text(fetched.body, fetched.content_type, patterns)
        except FetchError as exc:
            error = exc.code
        thin = lines is not None and sum(map(len, lines)) < MIN_TEXT_CHARS
        if thin:
            report.unwatchable.append(url)
        for owner, fields in sorted(source.users.items()):
            previous = old_index[owner].get(url)
            if error is not None:
                entry = Entry(**{**(previous or Entry()).__dict__})
                entry.consecutive_failures += 1
                entry.last_error = error
                report.pending.setdefault(owner, {})[url] = (entry, None)
                report.failed.setdefault(owner, []).append((url, entry.consecutive_failures, error))
                continue
            assert lines is not None
            if thin:
                entry = Entry(fetched_at=now, unwatchable=True)
                report.pending.setdefault(owner, {})[url] = (entry, None)
                continue
            digest = text_hash(lines)
            if previous is not None and previous.sha256 == digest:
                kept = Entry(**{**previous.__dict__})
                kept.consecutive_failures, kept.last_error, kept.unwatchable = 0, None, False
                report.pending.setdefault(owner, {})[url] = (kept, None)
                continue
            entry = Entry(
                sha256=digest,
                fetched_at=now,
                text_file=f"{url_key(url)}.txt",
            )
            report.pending.setdefault(owner, {})[url] = (entry, lines)
            if previous is None or previous.sha256 is None:
                report.baselines += 1  # first sight of this URL: a baseline, never an issue
            else:
                old_lines = read_text(snapshot_dir / owner, previous)
                report.changed.setdefault(owner, []).append(
                    Change(url, sorted(fields), diff_excerpt(old_lines, lines))
                )
    return report


def write_snapshots(report: Report, snapshot_dir: Path) -> None:
    """The only place this script writes. Unchanged files are left untouched."""
    for owner, entries in report.pending.items():
        directory = snapshot_dir / owner
        directory.mkdir(parents=True, exist_ok=True)
        index = load_index(directory)
        for url, (entry, lines) in entries.items():
            index[url] = entry
            if lines is not None and entry.text_file:
                (directory / entry.text_file).write_text("\n".join(lines) + "\n", encoding="utf-8")
        payload = {u: e.to_json() for u, e in sorted(index.items())}
        text = json.dumps(payload, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
        target = directory / "index.json"
        if not target.exists() or target.read_text("utf-8") != text:
            target.write_text(text, encoding="utf-8")


# --------------------------------------------------------------------------- GitHub issues


class GitHub:
    def __init__(self, client: httpx.Client, repo: str, token: str) -> None:
        self.client = client
        self.repo = repo
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": USER_AGENT,
        }

    def _call(self, method: str, path: str, **kwargs: Any) -> Any:
        response = self.client.request(
            method,
            f"https://api.github.com/repos/{self.repo}{path}",
            headers=self.headers,
            **kwargs,
        )
        if response.status_code >= 400:
            raise RuntimeError(f"GitHub {method} {path} failed with {response.status_code}")
        return response.json() if response.content else None

    def ensure_label(self) -> None:
        response = self.client.get(
            f"https://api.github.com/repos/{self.repo}/labels/{LABEL}", headers=self.headers
        )
        if response.status_code == 404:
            self._call(
                "POST",
                "/labels",
                json={
                    "name": LABEL,
                    "color": "0F766E",
                    "description": "Provider rules to re-check",
                },
            )
        elif response.status_code >= 400:
            raise RuntimeError(f"GitHub label lookup failed with {response.status_code}")

    def find_open(self, marker: str) -> dict[str, Any] | None:
        page = 1
        while True:
            issues = self._call(
                "GET",
                "/issues",
                params={"labels": LABEL, "state": "open", "per_page": 100, "page": page},
            )
            for issue in issues:
                if "pull_request" not in issue and marker in (issue.get("body") or ""):
                    return dict(issue)
            if len(issues) < 100:
                return None
            page += 1

    def create(self, title: str, body: str) -> dict[str, Any]:
        return dict(
            self._call("POST", "/issues", json={"title": title, "body": body, "labels": [LABEL]})
        )

    def update(self, number: int, body: str) -> None:
        self._call("PATCH", f"/issues/{number}", json={"body": body})

    def comment(self, number: int, body: str) -> None:
        self._call("POST", f"/issues/{number}/comments", json={"body": body})

    def close(self, number: int) -> None:
        self._call(
            "PATCH", f"/issues/{number}", json={"state": "closed", "state_reason": "completed"}
        )


def change_marker(owner: str) -> str:
    return f"<!-- merqli-rules-watch:provider={owner} -->"


def unreachable_marker(owner: str) -> str:
    return f"<!-- merqli-rules-watch:provider={owner};kind=unreachable -->"


CHECKLIST = (
    "- [ ] Review the change\n"
    "- [ ] Update `providers.yaml`\n"
    "- [ ] Bump `verified_at`\n"
    "- [ ] Close this issue\n"
)


def _changes_markdown(changes: list[Change]) -> str:
    parts = []
    for change in changes:
        fields = ", ".join(f"`{f}`" for f in change.fields)
        parts.append(f"### {change.url}\n\nUsed by: {fields}\n\n```diff\n{change.diff}\n```\n")
    return "\n".join(parts)


def sync_change_issue(gh: GitHub, owner: str, name: str, changes: list[Change]) -> None:
    """One open issue per provider. Never closed here: a person closes it after reviewing."""
    marker = change_marker(owner)
    intro = f"The pages that {name}'s rules depend on changed."
    body = f"{marker}\n\n{intro}\n\n{_changes_markdown(changes)}\n{CHECKLIST}"
    existing = gh.find_open(marker)
    if existing is None:
        gh.create(f"[provider-rules] {name}: pages changed", body)
    else:
        gh.update(int(existing["number"]), body)
        gh.comment(int(existing["number"]), f"New changes found.\n\n{_changes_markdown(changes)}")


def sync_unreachable_issue(
    gh: GitHub, owner: str, name: str, failing: list[tuple[str, int, str]], all_ok: bool
) -> None:
    marker = unreachable_marker(owner)
    existing = gh.find_open(marker)
    if failing:
        lines = "\n".join(f"- {url}: `{err}` ({n} runs in a row)" for url, n, err in failing)
        intro = f"These sources failed on {UNREACHABLE_AFTER} or more runs in a row."
        body = f"{marker}\n\n{intro}\n\n{lines}\n"
        if existing is None:
            gh.create(f"[provider-rules] {name}: source unreachable", body)
        else:
            gh.update(int(existing["number"]), body)
    elif existing is not None and all_ok:
        gh.comment(int(existing["number"]), "All sources work again. Closing.")
        gh.close(int(existing["number"]))


def sync_issues(
    gh: GitHub, report: Report, names: dict[str, str], sources: dict[str, Source]
) -> None:
    gh.ensure_label()
    for owner, changes in sorted(report.changed.items()):
        sync_change_issue(gh, owner, names.get(owner, owner), changes)
    for owner in sorted(report.pending):
        entries = report.pending[owner]
        failing = [
            (url, e.consecutive_failures, e.last_error or "error")
            for url, (e, _) in sorted(entries.items())
            if e.consecutive_failures >= UNREACHABLE_AFTER
        ]
        all_ok = all(e.consecutive_failures == 0 for e, _ in entries.values())
        sync_unreachable_issue(gh, owner, names.get(owner, owner), failing, all_ok)


# --------------------------------------------------------------------------- main


def summary(report: Report, names: dict[str, str], dry_run: bool) -> str:
    out = [f"URLs checked: {report.urls}", f"Baselines created: {report.baselines}"]
    out.append(f"Providers with changes: {len(report.changed)}")
    for owner, changes in sorted(report.changed.items()):
        for change in changes:
            out.append(f"  changed [{names.get(owner, owner)}] {change.url}")
            if dry_run:
                out.append("\n".join("    " + line for line in change.diff.splitlines()))
    failing = [(o, f) for o, fs in report.failed.items() for f in fs]
    out.append(f"Fetch failures: {len(failing)}")
    for owner, (url, n, err) in sorted(failing):
        out.append(f"  failed [{names.get(owner, owner)}] {url}: {err} ({n} in a row)")
    if report.unwatchable:
        out.append(f"Unwatchable (JavaScript shell or too little text): {len(report.unwatchable)}")
        out += [f"  {url}" for url in sorted(report.unwatchable)]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--dry-run", action="store_true", help="compare and print; write nothing")
    parser.add_argument("--fixtures", type=Path, help="read pages from DIR instead of the network")
    parser.add_argument("--snapshots", type=Path, default=SNAPSHOT_DIR, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    raw = yaml.safe_load(PROVIDERS_YAML.read_text("utf-8"))
    sources, names = collect_urls(raw)
    rules = yaml.safe_load(RULES_FILE.read_text("utf-8")) if RULES_FILE.exists() else {}
    fetch: Fetch = fixture_fetcher(args.fixtures) if args.fixtures else PoliteFetcher(rules=rules)
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    report = run_watch(sources, fetch, args.snapshots, rules, now)
    print(summary(report, names, args.dry_run))
    if args.dry_run:
        return 0

    token, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if token and repo:
        try:
            with httpx.Client(timeout=TIMEOUT_S) as http:
                sync_issues(GitHub(http, repo, token), report, names, sources)
        except RuntimeError as exc:
            # Snapshots stay as they were, so the next run finds the same change and retries.
            print(f"error: {exc}", file=sys.stderr)
            return 1
    else:
        print("GITHUB_TOKEN or GITHUB_REPOSITORY not set: issues skipped.")
    write_snapshots(report, args.snapshots)
    return 0


if __name__ == "__main__":
    sys.exit(main())
