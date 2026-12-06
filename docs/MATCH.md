# Match & Ready

A founder pastes a URL, answers three taps, and sees which payment providers accept them, the best
fit with the fee maths, how ready their site looks for that provider's review, and what to fix.
No sign-up, free tier, nothing stored.

Two scores, never mixed:

- **Fit** comes from the answers plus provider rules. A URL never changes fit.
- **Readiness** comes from the URL scan, per provider.

## Where things live

| Piece | Path |
|---|---|
| Provider rules (the only place provider facts live) | `sdk/merqli/match/data/providers.yaml` |
| Loader and schema | `sdk/merqli/match/data.py` |
| Matcher, fee maths, readiness, fixes | `sdk/merqli/match/{engine,fees,readiness,fixes}.py` |
| Scanner | `sdk/merqli/scan/` |
| Shared orchestration and Markdown report | `sdk/merqli/core/check.py` |
| CLI | `merqli check URL` |
| Texts (EN, NB), shared with the web app | `sdk/merqli/data/messages.{en,nb}.json` |
| Browser matcher (TypeScript port) | `web/src/match/` |
| Page | `web/src/pages/Start.tsx`, `web/src/start/` |
| API Worker | `worker/api/` (see `docs/DEPLOY.md`, Part C) |

## Algorithm

1. **Hard filters** (entity, country, each product sold). A rule is `yes`, `no` or `check`. `no`
   moves the provider to "Not available" with the reason and source. `check` keeps it in the list
   as **Verify with provider** (it ranks below `yes`). A skipped answer is `check`, never a guess.
2. **Fit score, 0-100**, base 50, every adjustment is a `Reason` with its points:
   fee up to +30 (cheapest fee / this fee), feature yes +5 / no -15 (subscriptions, license keys),
   Merqli adapter available +5 / planned +2, any `check` -15. A fee that omits a fixed local part is
   marked approximate, scores a neutral 15 and is left out of the "cheapest" baseline.
3. **Ranking**: eligible before needs-check, then fit, then lower fee, then id.
   Sections: main, "Processors: you handle VAT yourself" (when you want a Merchant of Record), not
   available. Lemon Squeezy is never ranked; it is listed under "Not available" with the reason.
4. **Fees** are integer minor units. Percentages are decimal strings handled with `Decimal`
   (Python) or `BigInt` (TypeScript), rounded half up once at the end.

There is no provider-specific `if` in code. Adding a provider is a data change.

### Cross-language contract

`sdk/tests/golden/personas_snapshot.json` is produced by Python
(`MERQLI_UPDATE_GOLDEN=1 pytest sdk/tests/test_match_engine.py`) and the TypeScript matcher must
reproduce it exactly (`npm test` in `web/`). `web/src/generated/providers.json` is exported from the
YAML by `python scripts/export_web_data.py`; a test fails when it is stale.

## Scanner

Async httpx, stdlib `html.parser`, UA `Merqli-ReadinessCheck/1.0 (+https://merqli.com/bot)`, at most
5 redirects, 8 s in total, 2 MB per page, up to 8 candidate pages (linked first, then common paths
in en, nb, pl, de).

- **SSRF**: http/https only, ports 80/443, no credentials, every redirect hop re-validated, every
  resolved address must be public (IPv4-mapped, NAT64, 6to4, Teredo, CGNAT, link-local and
  metadata ranges blocked), and the socket is pinned to the validated address when we open it.
- **Checks** (18): `pass | warn | fail | unknown` with evidence. A JavaScript-only page or a bot
  challenge gives `unknown`, never `fail`.
- **Readiness** maps a provider's `site_requirements` onto the checks: required fail is blocked
  (red), recommended fail is attention (amber), `manual` is never automatic (grey), unknown is
  "could not check". The score reads "6 of 7 ready".
- **Fix list**: ordered by what holds up the top-ranked provider first; carries the Paddle
  `mor_clause` copy text and the bot-allow steps (with the provider's own user agent where known).

## Connect data

Each provider may carry a `connect:` block in `providers.yaml`: `capabilities` (what the API can
automate, e.g. `webhook_create`, `product_create`), `test_env`, `python_sdk`, `key_permissions`,
`links`, `oauth`, `test_cards`, `golive_manual`, `golive_verified` and `sources`. The `/start`
Connect panel and later `merqli connect` read it. Rules: every block lists http(s) sources; a link
or test card value of `check` means unverified and is never shown (the panel falls back to the
docs source and shows no test cards); `yes`/`no` are normalised after YAML 1.1 parsing. The
capability line says "automated" only when the adapter exists and the API can create the webhook
and product; otherwise "manual", or "coming soon" while the adapter is missing.

## Updating the rules

1. Edit `providers.yaml`. Every rule group needs a source URL; a test fails without one, and warns
   when a group inherits the provider's primary source. Set `verified_at` (a test warns after
   120 days).
2. Quote country codes (`"NO"`): bare `NO` is boolean false in YAML 1.1; the loader rejects it.
3. Update `connect:` the same way; clear a `check` only after reading the provider's docs.
4. `python scripts/export_web_data.py`, then `pytest` and `npm test` in `web/`. If scores change on
   purpose, regenerate the golden snapshot and review the diff.

## Honesty rules

- "A green check means your site looks ready. It is not an approval."
- Every `check` shows "Verify with provider" and a source link.
- The page shows "Provider rules checked {date}" (the oldest `verified_at`).
- The tax and formation disclaimer is shown on the report.
- We do not store the URL or the answers. The API never logs them.

## Voice and copy lint

Copy rules are in [`VOICE.md`](VOICE.md) and `scripts/copy_rules.yaml`; `python scripts/lint_copy.py`
runs in CI over the web and SDK message files. Norwegian strings that need a native look are in
[`COPY_REVIEW.md`](COPY_REVIEW.md).
