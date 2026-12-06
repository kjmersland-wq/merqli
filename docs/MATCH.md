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
| Texts (en, no, pl, sv, de), shared with the web app | `sdk/merqli/data/messages.{en,no,pl,sv,de}.json` |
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
   marked approximate, scores a neutral 15 and is left out of the "cheapest" baseline. A provider
   with `fees.quote_only: true` (no published rate) is treated the same way with reason
   `quote_only`: the UI says "Pricing on request" and shows no "you keep" number.
3. **Ranking**: eligible before needs-check, then fit, then lower fee, then id.
   Sections: `main`, `other_model` (the role you did not pick, see below) and not available. Lemon Squeezy is never ranked; it is listed under "Not available" with the reason.
4. **Fees** are integer minor units. Percentages are decimal strings handled with `Decimal`
   (Python) or `BigInt` (TypeScript), rounded half up once at the end.

There is no provider-specific `if` in code. Adding a provider is a data change.

## Who handles VAT and sales tax

`Answers.tax_handling` is `mor`, `self` or `unsure` (default). It replaces `wants_mor`, which is
accepted for one release (`true` maps to `mor`, `false` to `self`; the new field wins when both
are present). Optional fine-tune answers: `monthly_sales` (`under_20`, `20_to_200`, `over_200`) and
`buyers` (`mostly_home_country`, `eu`, `worldwide`; default `worldwide`).

- `mor`: Merchants of Record are main, processors are `other_model` ("If you handle tax yourself").
- `self`: processors are main, Merchants of Record are `other_model` ("Merchant of Record options:
  they handle tax for you, for a fee") and get a role badge.
- `unsure`: everything ranks together, every card carries a role badge, and
  `Recommendation.tax_advice` holds a deterministic suggestion. Providers of the recommended role
  get `TAX_ADVICE_BONUS` fit points, shown as a Reason. Eligibility still sorts first, so a
  recommended role with only "verify" providers can rank below an eligible provider of the other.

Advice lives in `sdk/merqli/match/tax.py` (TypeScript port: `web/src/match/tax.ts`):

1. **Data-forced**: if no provider of one role is eligible or `check` for the answers, the other
   role is recommended with high confidence and the reason says why.
2. Otherwise at most five named scored rules vote: `solo_entity`, `consumers_regions`,
   `low_volume`, `high_volume_company`, `subscriptions_regions`. The higher side wins; a tie goes to
   a Merchant of Record with "Start simple. You can switch later." Confidence is `high` for a gap of
   4 or more, `medium` for 2 or 3, otherwise `low`.
3. A worked example compares the cheapest candidate of each role with `compute_fee`. A yearly gap
   appears only when `monthly_sales` is set and neither fee is approximate. It counts provider
   fees only and says so; Merqli never invents the cost of doing tax work.

The sourced `tax_context` block in `providers.yaml` (EU One Stop Shop and its EUR 10,000 threshold
for sellers established in one member state, Poland's VAT exemption threshold) feeds the explainer
and the rule sources. A fact without a source is never shown; the UI says "Check with a local
adviser." Poland's threshold is `confidence: secondary`: gov.pl's deregulation page gives PLN
240,000, while the English podatki.gov.pl page still lists PLN 200,000 (checked 2026-12-06).

Provider fields added in 2.5e: `role_source` (an official page stating the role, or `check`;
required for every Merchant of Record) and `payout` (a sourced `{summary: {en, no, pl, sv, de}}`, filled only
where verified).

### Cross-language contract

`sdk/tests/golden/personas_snapshot.json` is produced by Python
(`MERQLI_UPDATE_GOLDEN=1 pytest sdk/tests/test_match_engine.py`) and the TypeScript matcher must
reproduce it exactly (`npm test` in `web/`). `web/src/generated/providers.json` is exported from the
YAML by `python scripts/export_web_data.py`; a test fails when it is stale.

## Scanner

Async httpx, stdlib `html.parser`, UA `Merqli-ReadinessCheck/1.0 (+https://merqli.com/bot)`, at most
5 redirects, 8 s in total, 2 MB per page, up to 8 candidate pages (linked first, then common paths
in en, no, pl, de).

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

## Freshness

Each provider card and the Connect panel show "Rules checked <date>" from that provider's own
`verified_at`, in the page language. After 120 days (`STALE_AFTER_DAYS`; exactly 120 is still fresh)
a warning badge says the rules may be out of date and links to the provider's source. TypeScript
(`web/src/match/freshness.ts`) and Python (`sdk/merqli/match/freshness.py`) take `today` as an
input and share one test table (`sdk/tests/golden/freshness_cases.json`). `python
scripts/check_staleness.py` prints `::warning::` annotations for stale providers and their connect
blocks; CI runs it as a non-failing step, next to the existing pytest warning about inherited
sources. The weekly watcher ([`WATCHER.md`](WATCHER.md)) tells you when a source page changed.

## Updating the rules

1. Edit `providers.yaml`. Every rule group needs a source URL; a test fails without one, and warns
   when a group inherits the provider's primary source. Set `verified_at` (a test warns after
   120 days).
2. Quote country codes (`"NO"`): bare `NO` is boolean false in YAML 1.1; the loader rejects it.
3. Update `connect:` the same way; clear a `check` only after reading the provider's docs.
4. `python scripts/export_web_data.py`, then `pytest` and `npm test` in `web/`. If rankings change,
   regenerate the golden snapshot (`MERQLI_UPDATE_GOLDEN=1 pytest sdk/tests/test_match_engine.py`),
   update `sdk/tests/golden/personas_input.json` expectations and review the diff.
5. Bump `verified_at` only for the provider you actually re-checked.

## Honesty rules

- "A green check means your site looks ready. It is not an approval."
- Every `check` shows "Verify with provider" and a source link.
- The page shows "Provider rules checked {date}" (the oldest `verified_at`), and each provider
  shows its own date.
- The tax and formation disclaimer is shown on the report.
- We do not store the URL or the answers. The API never logs them.

## Voice and copy lint

Copy rules are in [`VOICE.md`](VOICE.md) and `scripts/copy_rules.yaml`; `python scripts/lint_copy.py`
runs in CI over the web and SDK message files. Norwegian strings that need a native look are in
[`COPY_REVIEW.md`](COPY_REVIEW.md).
