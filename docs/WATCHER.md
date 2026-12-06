# Provider rules watcher

Providers change their pricing, country lists and terms without telling anyone. The watcher
checks every page that `sdk/merqli/match/data/providers.yaml` depends on, once a week, and opens
a GitHub issue when one of them changes. It never edits `providers.yaml`. A person reads the
change, updates the rules and bumps `verified_at`.

## What it checks

Every source URL in `providers.yaml`: `*_source` fields, `countries.source`, `extra_sources`,
`entity_overrides.*.source`, `connect.sources`, `payout.source`, `role_source`, the sources in
`tax_context`, and `excluded[].source`. A value of `check` is skipped. URLs are de-duplicated and
each one remembers which providers and which YAML fields use it.

For each URL it fetches the page, keeps the readable text (`<main>` or `<article>` when there is
one; scripts, navigation, footers, forms and cookie banners are dropped), collapses whitespace,
removes noise such as copyright years, timestamps and long tokens, and stores the result.

| Where | What |
|---|---|
| `data/provider-snapshots/<provider_id>/index.json` | per URL: `sha256`, `fetched_at`, `text_file`, `consecutive_failures`, `last_error`, `unwatchable` |
| `data/provider-snapshots/<provider_id>/<sha1(url)[:12]>.txt` | the normalized text, so a diff can be shown |

`fetched_at` is the time the stored text last changed, so a quiet week produces no commit.
`tax_context` and the excluded providers get their own folders, named after those keys.

Pages with under 200 characters of text are JavaScript shells. They are marked `unwatchable`, never
hashed, and listed once in the run summary. The first time a URL is seen it only creates a
baseline; no issue is opened.

How it behaves toward the sites: User-Agent `Merqli-RulesWatch/1.0 (+https://github.com/kjmersland-wq/merqli)`,
20 second timeout, two retries with backoff, `Retry-After` honored, at most one request a second
per host, 3 MB per page, five redirects, no cookies.

## Reading an issue

- **`[provider-rules] <Name>: pages changed`**: one open issue per provider, found by a hidden
  marker `<!-- merqli-rules-watch:provider=<id> -->`. The body lists each changed URL, the YAML
  fields that use it (so you know which rule groups to re-check) and a diff of the normalized
  text, cut to about 60 lines. When the issue is already open, the body is replaced and the new
  diff arrives as a comment. **The watcher never closes it.**
- **`[provider-rules] <Name>: source unreachable`**: a URL failed on two runs in a row (the error
  or HTTP status is listed). It closes itself, with a comment, once every URL of that provider
  works again. A moved page needs a new URL in `providers.yaml`.

## Updating a rule after an issue

1. Open the linked source and the diff. Decide whether the rule changed or only the wording did.
2. Edit `providers.yaml` and bump that provider's `verified_at`.
3. `python scripts/export_web_data.py`
4. If rankings changed: `MERQLI_UPDATE_GOLDEN=1 pytest sdk/tests/test_match_engine.py`, then check
   that `npm test` in `web/` still passes.
5. Run the checks, commit, push, and close the issue.

## Adding a host rule

`scripts/watch_rules.yaml` holds `ignore_patterns` (regular expressions removed from every line
before hashing) and `hosts`. Per host you can add `ignore_patterns` and `markdown: true`, which
tries `<url>.md` first (Mintlify and ReadMe docs serve clean Markdown there) and falls back to the
HTML page. No host is switched on by default; open the `.md` route in a browser first.

## Running it locally

```bash
python scripts/provider_rules_watch.py --dry-run                 # fetch, compare, print; writes nothing
python scripts/provider_rules_watch.py --fixtures DIR --dry-run  # offline: DIR/<sha1(url)[:12]>.html
python scripts/provider_rules_watch.py                           # writes snapshots (no issues without a token)
```

Issues need `GITHUB_TOKEN` and `GITHUB_REPOSITORY`. If a GitHub call fails, the run exits with an
error and does not write snapshots, so the next run finds the same change and tries again. The
script writes only under `data/provider-snapshots/`.

## The workflow

`.github/workflows/provider-rules-watch.yml` runs on Mondays at 05:00 UTC and on demand
(Actions, "Provider rules watch", Run workflow). It needs `contents: write` and `issues: write`,
which the file requests. It commits snapshot changes as `chore(rules-watch): snapshot update`.

### If the push is rejected

The job fails on purpose and the issues are already open. Usual cause: a branch protection rule on
`main` that blocks the Actions bot. Either allow the bot to push to `main` (Settings, Branches), or
run the script yourself and commit `data/provider-snapshots/`. The workflow does not try other
ways around it.

### Cloudflare rebuilds

Snapshots live outside `web/`, but Cloudflare may still rebuild on that commit. In the Cloudflare
project, set build watch paths to include only `web/**`, `sdk/**` and `config/**` to skip it.

## Tests

`sdk/tests/test_rules_watch.py` runs without network: the URL collector against the real
`providers.yaml`, the normalizer, hashing, thin pages, diff limits, the GitHub client behind
`httpx.MockTransport`, the failure counter, first-run baselines, and a check that
`providers.yaml` is byte-identical after a run. A fixture makes any test that opens a real socket
fail.
