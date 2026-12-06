> **Superseded in part.** Pricing, provider order and the milestone list are now in [`MILESTONES.md`](MILESTONES.md). Where the two disagree, `MILESTONES.md` wins.

# Merqli — Claude Code master prompt

## Kort på norsk (les dette først)

Dette dokumentet er **arbeidsordren** du limer inn i Claude Code. Selve prompten under er på engelsk fordi Claude Code jobber mer presist på engelsk. `CLAUDE.md` i samme mappe er **prosjektets grunnlov**: kopier den til rotmappa i det nye GitHub-repoet før du starter.

Slik starter du, steg for steg:

1. Opprett et tomt GitHub-repo (f.eks. `merqli`). Ikke last opp hemmeligheter.
2. Kopier `CLAUDE.md` til repo-roten. Kopier gjerne også dette filnavnet inn som `docs/MASTER_PROMPT.md`.
3. Åpne mappa i Claude Code (krever Claude Pro, $20/mnd, eller høyere — gratisplanen har ikke Claude Code).
4. Lim inn seksjonen **MASTER PROMPT** under, og avslutt med: *Start with Milestone 0 only. Stop when the verify checklist passes and wait for me.*
5. Etter hver milepæl: kjør sjekklisten, se på resultatet, og si «proceed to milestone N» først når du er fornøyd.
6. Ikke registrer domenet ennå hvis du vil tenke. Når du er klar: Cloudflare Registrar, at-cost (se nedenfor). **Ikke be Claude Code om å kjøpe domenet automatisk.**
7. Produktnavn i koden er plassholderen **Merqli**. Bytt globalt senere hvis du velger et annet av de ledige navnene.

Arbeidsregler for deg: én milepæl om gangen, aldri «bygg alt». Du er produkt-eier. Claude Code er utførende.

---

# MASTER PROMPT

You are building **Merqli**, an open-source Python billing SDK/CLI plus a small web app for indie founders and developers.

Work in this repository only. Follow `CLAUDE.md` as the constitution. If a later instruction conflicts with `CLAUDE.md`, `CLAUDE.md` wins unless I explicitly override it.

## What Merqli is

A simple, premium tool that lets a founder:

1. Connect a project to Stripe, Dodo Payments, Freemius, Polar, and Paddle through **one Python API** (checkout link, webhook verify + normalize, subscription/license status).
2. Understand **Merchant of Record vs plain processor** (who is the seller, who handles VAT/OSS, what the founder still owes).
3. Look up **sourced, dated costs of establishing a business** in chosen countries (start with Poland, Norway, Estonia, US Delaware/Wyoming, UK).
4. Watch a **Polish działalność nierejestrowana quarterly revenue cap** (2026: 10,813.50 PLN = 225% of the 4,806 PLN minimum wage) and warn at 70/90/100%.

It is **not** a payment processor, not a tax authority, and not legal or accounting advice. Every tax/establishment surface shows a short disclaimer and `as_of` + source URL.

## Product name and domains

Placeholder brand: **Merqli**. Package: `merqli`. CLI: `merqli`. Default site: merqli.com (not registered by us).

Top .com candidates verified unregistered via Verisign RDAP `GET https://rdap.verisign.com/com/v1/domain/NAME.com` returning HTTP 404 on 2026-12-06 (Europe/Warsaw). HTTP 200 with a registry object means taken. Do **not** register any domain yourself.

Ranked recommendation:

1. merqli.com — short invented mark, easy in English and Norwegian
2. omseta.com — from Norwegian *omsetning* (turnover/revenue)
3. gryndly.com — playful take on Norwegian *gründer*
4. duesora.com — invented English, “dues” + soft ending
5. stiftly.com — from *stiftelse* / founding a company
6. revenkit.com — immediately readable “revenue kit”
7. foundbill.com — founder + billing, descriptive
8. bootbill.com — bootstrapping + billing
9. mercready.com — “merchant-ready”
10. startmor.com — start with a Merchant of Record

If I later pick another name, rename consistently (package, CLI, UI strings, docs) in one dedicated change.

## What to copy from the best tools (do not reinvent)

From **revenue-sdk** (TypeScript, MIT — study ideas, do not copy code verbatim):

- Thin adapter, fat client (`create_client(provider)`).
- Normalized models with `raw` payloads kept untouched.
- Money as **integer minor units** + lowercase ISO currency. Never float.
- Unified subscription status: `incomplete | trialing | active | past_due | unpaid | paused | canceled`. `canceled` is terminal only. Scheduled cancel is `cancel_at_period_end=True` with status unchanged.
- `Capabilities` flags; unsupported features **raise** (never silently drop).
- Standalone `verify_webhook` / `parse_webhook` (no client required). Constant-time compare. Raw body only. Default 300s timestamp tolerance where the scheme has a timestamp.
- Idempotency key on every event (`{provider}:{id}` or SHA-256 of the raw body).
- In-memory **testing provider** plus `sign_webhook()` for tests.
- Tree-shakable / optional extras so unused providers are not required.
- A testing surface and contract tests per adapter (httpx mock transport).

From **Dodo CLI**: a `merqli init` command that writes `.env.example`, a webhook handler stub, and `COMPLIANCE.md`. Idempotent; never overwrite without `--force`.

Official Python SDKs exist (`dodopayments`, `stripe`, `polar-sdk`, `paddle-python-sdk`) — prefer **thin httpx adapters** in v0.1 so the library stays small and testable. Do not wrap the official SDK as a required runtime dependency.

## Gaps Merqli must fill (this is the product)

- **Python-first** SDK + CLI (no TypeScript SDK in v0.1).
- **Freemius adapter**: hosted checkout URL, `x-signature` hex HMAC-SHA256 of the raw body with the product secret, license validation, license/subscription webhooks. Entitlement is first-class (Freemius is license-centric / reseller).
- **`Entitlement` / license as a core object** for every provider. Stripe/Paddle have no native license keys — Merqli stores entitlements itself when the provider does not.
- **`seller_of_record` capability**: `"provider"` (Merchant of Record) vs `"merchant"` (the founder is the seller, e.g. plain Stripe). Amount model always has `gross`, `tax_collected`, `fee`, `net`, `payout_amount`, `payout_currency`, `fx_rate` (ints / Decimal rates, never float money). Tax hooks and invoice guidance appear only in merchant-of-record=`merchant` mode. MoR mode explains what the MoR handles and what remains the founder’s duty.
- **Quarterly revenue-limit watcher** for Polish działalność nierejestrowana, configurable year tables (2026 and 2027 minimum wage), PLN conversion hook (do not hard-code a legal FX rule — inject the rate, document that the accountant must confirm NBP timing). Alerts at 70/90/100%. Not tax advice.
- **Country establishment module**: YAML/JSON per country+entity with `as_of`, `valid_from`, `source_url`, `confidence` (`verified|secondary|estimate`), `next_review`, and a `residency_mismatch` flag (living in Poland does not move tax residency just because a company is formed elsewhere). Stale data (>90 days) is visually warned. Disclaimer on every view.
- **Web app** (dashboard, connect providers, establishment calculator, limit watcher) with a simple, clear, **premium/professional** UI in **English and Norwegian** from day one, structured so Polish (`pl`) is a later locale file, not a rewrite.
- Merqli itself is sold through **Dodo Payments** (Merchant of Record) using the pricing tiers below. Dogfood the SDK.

## Pricing tiers (implement exactly)

Sell via Dodo. Prices in USD. Annual = 10× monthly (two months free).

| Plan | Price | What they get |
|---|---|---|
| **Free** | $0 | Full open-source SDK + CLI (all adapters, init, local watcher, local establishment CLI). Docs. Web: 1 workspace, marketing site, calculator for 1 country, no hosted secrets, no hosted webhook relay. |
| **Pro** | $12/mo or $120/yr | Hosted dashboard: up to 3 projects, 3 providers, encrypted secret storage, hosted webhook endpoint + 30-day event log (10,000 events/mo), hosted cap watcher with email alerts, full country dataset + PDF export, MoR vs processor guide. |
| **Team** | $29/mo or $290/yr | Everything in Pro: 10 projects, 5 seats, 50,000 events/mo, 90-day log, shared workspace. |

Do **not** ship a lifetime plan in v1 (a handful of $99–149 sales in one quarter can breach the Polish unregistered-activity cap). If I later ask for a Founder lifetime SKU, it must be quantity-capped and easy to turn off.

Entitlements are the source of truth after Dodo webhooks (`subscription.*`, `payment.succeeded` / order.paid). Free is the default. Never block the open-source CLI/SDK behind a license key.

## Stack (near-free, GitHub + Cloudflare)

Keep it simple. Do not add services we do not need.

- **Monorepo** (this repo): `sdk/` (Python package), `cli` as part of the package, `web/` (frontend), `worker/` (API + webhooks), `data/establishments/` (YAML), `locales/` (en, nb).
- **SDK/CLI:** Python 3.11+, hatchling, httpx, pydantic v2, typer, pytest, ruff, mypy. Publish later to PyPI.
- **Web UI:** Vite + React + TypeScript on **Cloudflare Pages**. i18n with JSON message files and `/en` + `/nb` routes (default `en`, easy to add `/pl`). No heavy component library; a small internal design system (see CLAUDE.md).
- **API / webhooks:** **Cloudflare Python Workers** (GA) exposing a small FastAPI/ASGI app, or a thin Python Worker. Free plan is enough (100,000 req/day). Webhook handlers must stay well under CPU limits (HMAC + a D1 write).
- **Data:** Cloudflare **D1** (users, workspaces, projects, events, entitlements, alert state). **Workers Secrets** for the master encryption key and Merqli’s own Dodo keys. Optional R2 later for PDFs.
- **CI:** GitHub Actions — lint, typecheck, pytest, web build. No paid runners.
- **Email (Pro alerts, magic links):** start with a single provider behind an interface (Resend free tier is acceptable later). Milestone 9 can stub email.

**Why this stack:** I will host on GitHub and Cloudflare. The SDK must be Python. Python Workers keep the backend in one language. Pages is free and fits a static+SPA UI. D1 is enough for this data volume. Avoid Render free (spin-down breaks webhooks). Avoid a paid VM. If Python Workers block a milestone, fall back to a TypeScript Hono Worker for the HTTP edge only, and say so — do not silently switch.

## Security (non-negotiable)

- Never commit secrets. Never log secrets or raw license keys in error messages.
- Never store provider API keys or webhook secrets in plaintext in D1, git, or the client. Encrypt with a key from Workers Secrets (one field: `ciphertext`, `kid`, `alg`).
- Webhooks: read the raw body once, verify signature, then parse. Reject on failure with 401. Deduplicate on `idempotency_key`.
- Auth for the dashboard: magic link (or email code). No password database in v1 unless you have a solid existing pattern. Sessions are httpOnly, secure, SameSite cookies.
- CSP, rate limits on auth and webhooks, no open CORS.
- The public license-validation path (Freemius/Dodo/Polar-style) must not require a merchant secret in a shipped desktop app.

## How you will work

- Implement **one milestone at a time**. After each milestone, run its verify checklist, commit with Conventional Commits, and **stop**. Do not start the next milestone until I say so.
- Write tests with the feature, not after. No empty placeholders that pretend to work.
- Keep the UI boringly clear. No lorem ipsum in the final screens of a milestone. Use English source strings and Norwegian translations together.
- When uncertain about tax or Polish law, show a disclaimer and a `TODO(accountant)` — do not invent a rule.
- Do not register domains, create paid accounts, or spend money.

## Milestones

### Milestone 0 — Scaffold and design shell

Create the monorepo, tool configs, `README.md`, copy this project’s `CLAUDE.md`, design tokens, a Pages-ready web shell with EN/NB language switch, and empty routes: Home, Pricing, Docs stub, App sign-in stub. No real auth yet.

**Verify:** `ruff`, `pytest` (can be empty/smoke), `web` build. I can run the web app locally and see typography, color, spacing, light/dark, and a language switch that actually translates a handful of strings. Stop.

### Milestone 1 — SDK types

Pydantic v2 models: `Money`, `Customer`, `Checkout`, `Subscription` (7 statuses + `cancel_at_period_end` + `pause_at_period_end`), `Entitlement`, `Payout`, `WebhookEvent` (discriminated union + `raw` + `idempotency_key`), `Capabilities` including `seller_of_record`. Validation tests.

**Verify:** `pytest` green; invalid money/status rejected; amounts cannot be floats.

### Milestone 2 — Webhook crypto + testing provider

`verify_webhook` / `parse_webhook` for Stripe, Standard Webhooks (Dodo/Polar), Freemius. Pinned test vectors. `sign_webhook`. In-memory `TestingProvider` that implements the full provider interface (page size 2).

**Verify:** tests cover valid, invalid, and expired signatures; testing provider contract tests exist for other adapters to reuse.

### Milestone 3 — Dodo adapter

httpx adapter: `create_checkout`, get subscription, license validate/activate if applicable, webhook mapping (payments, subscriptions, license keys). Status mapping documented in `CLAUDE.md`. Map amounts into `gross/tax/fee/net` with `seller_of_record="provider"`.

**Verify:** contract tests with `httpx.MockTransport`. Optional: I can later run a Dodo test-mode live check; do not require live keys in CI.

### Milestone 4 — Stripe and Freemius adapters

Stripe: Checkout Session, billing portal, subscription webhooks, `seller_of_record="merchant"`. Freemius: checkout URL builder, redirect signature if documented, license get/validate, license webhooks, `seller_of_record="provider"`. Unknown events become `unknown`, never throw.

**Verify:** contract tests for both; capability flags differ correctly (e.g. Stripe `license_keys` merchant-side may be false while entitlements still work in Merqli).

### Milestone 5 — CLI `merqli init`

Typer command: choose MoR vs processor, provider, framework (FastAPI first; Flask/Django stubs later). Writes `.env.example`, webhook stub, `COMPLIANCE.md` (disclaimer + Polish cap pointer). `--force` to overwrite. Snapshot tests.

**Verify:** I can run `merqli init` in a temp folder twice (second run refuses without `--force`).

### Milestone 6 — Polish cap watcher (library + CLI)

`merqli.compliance.pl_unregistered`: quarterly accrued revenue in PLN, year tables 2026 (4806 * 225% = 10813.50) and 2027 (4950 * 225% = 11137.50), 70/90/100% alerts, injectable FX function. CLI `merqli limits`. Disclaimer in output.

**Verify:** unit tests for quarter boundaries and thresholds; no hidden legal claims.

### Milestone 7 — Establishment data + CLI

YAML for PL (JDG + nierejestrowana), NO (ENK/AS), EE (OÜ/e-Residency), US (DE/WY LLC), UK (Ltd) using the researched figures, each with `as_of`, sources, confidence. `merqli establish show PL jdg`. Always print disclaimer + `residency_mismatch` when the user country ≠ entity country.

**Verify:** I can render Poland and Estonia; stale `next_review` warns; missing source fails validation.

### Milestone 8 — Marketing site

Home, feature explanation, pricing table (Free/Pro/Team), docs index, language switch, footer disclaimer, dark/light. Professional layout per the design system. No fake testimonials.

**Verify:** visual review in both languages and both themes. Responsive down to 360px.

### Milestone 9 — Auth and dashboard shell

D1 schema, magic-link auth (email may be stubbed in dev with a printed link), session cookie, app chrome: Overview, Providers, Events, Entitlements, Limits, Establish, Settings. Empty states in EN/NB.

**Verify:** I can sign in locally, switch language, sign out. Schema migrations are documented.

### Milestone 10 — Connect a provider + hosted webhooks

Add a Dodo (test) provider: store secrets encrypted, Worker route verifies and normalizes, events appear in the Event log. List entitlements.

**Verify:** a signed test webhook (from the testing helper) shows up once (deduped on retry). Secrets are not readable from the API or logs.

### Milestone 11 — Hosted watcher + establishment calculator

UI for the cap watcher (manual entry and/or imported events) and the establishment calculator (country + entity, sources visible, PDF later if easy; otherwise a print-friendly page).

**Verify:** end-to-end with sample data in EN and NB.

### Milestone 12 — Bill Merqli via Dodo

Dodo products for Pro/Team monthly and yearly. Checkout from the Pricing or Settings page. Webhooks update workspace entitlements. Customer portal link. Feature gates in the web app only (SDK stays free). Test mode first.

**Verify:** I can complete a Dodo test-mode checkout and see the workspace become Pro; cancel/expiry returns it to Free.

### Milestone 13 — CI, security pass, launch checklist

GitHub Actions, wrangler production config (no secrets in git), dependency audit, README quickstart, `SECURITY.md`, launch checklist (domain, Dodo live keys, email, accountant review of the watcher copy).

**Verify:** CI green on a clean clone; checklist is filled with boxes I can tick.

Start now with **Milestone 0 only**. When its verify checklist passes, commit and stop.
