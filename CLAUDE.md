# CLAUDE.md

Merqli — Python SDK, CLI, and a small Cloudflare-hosted web app that helps indie founders connect a project to billing providers, understand Merchant of Record vs processor, look up sourced business-formation costs, and watch the Polish unregistered-activity revenue cap.

This file is the project constitution. Follow it over conversational convenience. Still 0.x: a clean model wins over backwards compatibility, but never break callers silently.

## Product

- **SDK + CLI** are open source and remain fully usable without an account.
- **Business model is hybrid** (see Pricing): Free (open-source SDK + CLI, MIT), Pro (one-time purchase per project), Monitor (optional subscription for ongoing value). Merqli itself is sold through **Polar** (Merchant of Record). Merqli does not use Dodo Payments or Paddle for its own sales; they remain providers the product helps you choose.
- **Providers, in build order:** Dodo, Stripe, Freemius, Paddle, Polar. Paddle is a first-class adapter, not an afterthought.
- **MCP server** exposes the same core functions as the CLI so the tool works inside Claude Code, Cursor, Windsurf and Codex.
- Languages: English (source, at the site root), Norwegian Bokmål (`no`), Polish (`pl`), Swedish (`sv`) and German (`de`). A new language is a new locale, not a fork; see `docs/I18N.md` for the checklist.
- Brand: **Merqli** (merqli.com). A rename would be one dedicated change.
- We are not a tax advisor, law firm, or payment processor. Tax and formation UIs always show a short disclaimer, `as_of`, and source URLs.

## Commands

- `pytest` — unit + adapter contract tests (no live network)
- `pytest -m live` — optional, env-gated live tests; never default CI
- `ruff check .` / `ruff format --check .`
- `mypy sdk`
- SDK/CLI: `pip install -e ".[dev]"` then `merqli --help`
- Web: `npm` scripts in `web/` (`dev`, `build`, `preview`). Dependencies are pinned to exact versions (`save-exact=true`); commit the lockfile and upgrade deliberately.
- Worker: `wrangler dev` / `wrangler deploy` (staging first)
- `npm run` / `wrangler` must not require production secrets in git

## Hard constraints

- Money is integer minor units (and `Decimal` only for FX rates, never for currency amounts). **No `float` money.**
- Every public model that maps a provider object keeps `raw` (untouched payload).
- IDs are `str`. Datetimes are timezone-aware UTC.
- Adapters are thin; `create_client(provider)` owns validation, capability gating, and at most one bounded retry on safe reads. Writes are not retried without an idempotency key.
- Unsupported features raise a typed `unsupported` error. Never drop a field silently.
- No module-level mutable client state (Workers may reuse isolates).
- No `print` of secrets. Error messages never echo API keys, webhook secrets, or license keys.
- Provider secrets in the web app are encrypted at rest with a key from Workers Secrets. Never plaintext in D1.
- Webhook verification uses the **raw body**, constant-time compare, and the documented signature scheme. Default timestamp tolerance 300s where the scheme has a timestamp. Freemius signs the body only (HMAC-SHA256 hex, product secret, `x-signature`).
- Do not add Lemon Squeezy as a provider (platform is winding down; stops processing 31 March 2027).
- **Connection model:** users connect with their own API keys (prefer restricted keys) or OAuth where the provider supports it (Stripe). In Free and Pro mode keys stay local (env/`.env`) and never pass through our servers. Only Monitor stores provider secrets, encrypted. The CLI/MCP create products and prices, register the webhook endpoint via API, write `.env` and generate handler code.
- **One core, two front ends:** CLI and MCP server call the same `core` functions. No business logic in `cli/` or `mcp/`. MCP tool output never contains secrets.
- Prices live in `config/pricing.json` only. Never hard-code a price in code, copy or tests.
- Do not register domains, open paid cloud accounts, or spend money unless the operator explicitly does it outside this agent.

## Architecture

```
sdk/merqli/          # installable package (CLI included)
  types.py           # normalized models
  money.py           # Money (integer minor units)
  capabilities.py
  client.py          # create_client (async)
  sync.py            # thin blocking facade over client.py (Django/Flask)
  errors.py
  http.py            # httpx wrapper, no leaked secrets
  webhooks/          # verify + parse helpers, shared crypto
  providers/base.py  # Provider protocol
  providers/<name>/  # adapter + webhook mapping + tests fixtures
  testing.py         # in-memory provider + sign_webhook
  match/             # provider rules (data/providers.yaml), fit scoring, fee math, readiness, fixes
  scan/              # site readiness scanner (SSRF-safe fetch, 18 checks)
  compliance/        # pl_unregistered watcher
  establish/         # YAML loader + renderer
  connect/           # plan() (pure), ConnectOps protocol + registry, keys, engine, doctor, fake_ops
  entitlements.py    # SQLite entitlement store (idempotent, out-of-order safe)
  init/              # `merqli init`: framework detection, templates (init/templates), planner
  simulate.py        # `merqli simulate` scenarios; listen.py: local verified-event receiver
  testing_events.py  # neutral event format + mapper used until provider adapters land
  core/              # shared functions: connect, create product/price, register webhook,
                     #   generate handler, status, switch provider, revenue limit
  cli/               # typer front end over core: init, connect, limits, establish, check
  mcp/               # MCP server front end over core (same functions, no extra logic)
web/                 # Vite + React + TS, Cloudflare Pages
worker/              # Python Worker / FastAPI ASGI: auth, API, webhooks
config/pricing.json  # single source of truth for prices
data/establishments/ # one YAML file per country+entity
locales/{en,no,pl,sv,de}.json
```

### Glossary

- **`seller_of_record: "provider"`**: the provider is the Merchant of Record. It sells to the customer, collects and remits tax, and pays you out (Dodo, Freemius, Paddle, Polar).
- **`seller_of_record: "merchant"`**: you sell. The provider is only the payment processor and you owe VAT/OSS yourself (Stripe).

### Provider interface (conceptual)

Providers: `dodo`, `stripe`, `freemius`, `paddle`, `polar`. Seller of record: Dodo, Freemius, Paddle, Polar = `"provider"`; Stripe = `"merchant"`. Paddle facts to encode in capabilities/docs: Merchant of Record, 5% + $0.50 per transaction, Paddle.js overlay/inline checkout on the merchant's own domain, strict seller review before going live (document this; do not promise approval).

A provider is an object (not a global singleton) with `name`, `capabilities`, and methods for checkout, customer, subscription, entitlement, portal, and payout where supported. Capabilities include at least:

- `seller_of_record`: `"provider"` (MoR/reseller) or `"merchant"` (founder is the seller)
- `hosted_checkout`, `customer_portal`, `license_keys`, `pause`, `pause_behaviors`

Amount fields on money-moving objects: `gross`, `tax_collected`, `fee`, `net`, `payout_amount`, `payout_currency`, `fx_rate`. MoR adapters fill tax as collected by the provider (not the founder’s output VAT). Processor adapters fill tax only when a tax API is actually used.

### Subscription status (do not relitigate)

`incomplete | trialing | active | past_due | unpaid | paused | canceled`

- `canceled` is terminal only.
- Cancel-at-period-end is a flag, not a status.
- Pause-at-period-end is a flag; `paused` only after it takes effect.

Map provider-specific states explicitly in each adapter (document the table next to the adapter). If a mapping is unknown, fail the test — do not guess in production; prefer a conservative status plus `raw`.

### Webhook event types

`checkout.completed | order.paid | subscription.created | subscription.updated | subscription.canceled | license.issued | customer.updated | refund.created | unknown`

`idempotency_key` is always set. Unknown provider types parse as `unknown`. `refund.created` should note `initiated_by: provider | merchant` when known.

Signature schemes (verify against official docs, do not invent):

| Provider | Header | Signed payload | Key |
|---|---|---|---|
| Stripe | `stripe-signature` | `{t}.{body}` | secret verbatim, hex `v1=` |
| Dodo / Polar | Standard Webhooks (`webhook-id`, `webhook-timestamp`, `webhook-signature`) | `{id}.{ts}.{body}` | Dodo: strip `whsec_`, base64-decode. Polar: same for secrets generated on/after 2026-09-08; older secrets use the UTF-8 bytes of the full `whsec_...` string. The SDK tries both for Polar. |
| Paddle | `paddle-signature` (`ts=` / `h1=`) | `{ts}:{body}` | secret verbatim, hex |
| Freemius | `x-signature` | body only | product secret, hex HMAC-SHA256 |

### `merqli init` and `merqli connect`

`init` writes `.env.example`, a FastAPI webhook stub, and `COMPLIANCE.md`. Idempotent. `--force` overwrites. Asks MoR vs processor so the stub and compliance notes differ. `connect` takes the user's own key (restricted where possible) or runs OAuth (Stripe), creates the product/price, registers the webhook endpoint through the provider API, writes `.env` and generates the handler. Re-running must not duplicate products or webhooks.

### MCP server

Exposes: connect provider, create product/price, register webhook, generate handler, check status, switch provider, check revenue limit. Thin layer over `core`. Reads secrets from the local environment only. Docs include Claude Code install (`claude mcp add`) and config snippets for Cursor, Windsurf and Codex.

## Web app and design system

Audience: solo founders. The UI must feel **calm, premium, and clear** — closer to a well-set document than to a crowded SaaS dashboard. Whitespace is a feature. One accent color. No decorative gradients, no generic Tailwind-default look, no fake testimonials.

### Visual tokens

**Brand colours (fixed, exact):** teal `#0F766E`, ink `#14161A`, paper `#F7F4EE`, white `#FFFFFF`. Logo and favicon sources live in `brand/` (never redraw the mark; regenerate derived files with `brand/build.py`). They appear in `web/src/styles/tokens.css` as `--brand-teal`, `--brand-ink`, `--brand-paper`, `--brand-white`.

**Color (light):** page = paper, surface = white, text = ink, accent = teal (accent-hover `#0B5E58`), muted `#565B64`, line `#E2DDD1`, warning `#92400E`, danger `#B42318`, focus ring = teal.

**Color (dark):** page = ink, surface `#1B1E23`, text = paper, muted `#A3A9B3`, line `#2C3138`. Filled accent surfaces keep the exact teal with white text (5.47:1). Teal text on ink is only 3.3:1, so links and small accent text use `--accent-text` `#3DB8AC` (7.5:1) in dark mode.

**Type:** headings — [Fraunces](https://fonts.google.com/specimen/Fraunces) (optical size, not italic everywhere). Body/UI — [Inter](https://rsms.me/inter/) or Geist if we vendor it. Numbers for money: `font-variant-numeric: tabular-nums`. Code and IDs: a monospaced font (Geist Mono or IBM Plex Mono), 13–14px.

**Scale:** 12, 14, 16, 18, 24, 32, 40, 56. Body 16px / 1.5. Headings 1.15–1.2 with tight tracking on large sizes. 8px spacing grid. Page padding 24px (mobile) / 40px. Content max 1120px. Radius 8px (buttons, inputs, cards). Cards: 1px line, no heavy drop shadow. Button height 40px.

**Themes:** light/dark via a class on `html`, follow `prefers-color-scheme`, allow a user override stored locally. **Motion:** 150–200ms opacity/transform only; honor `prefers-reduced-motion`.

**Accessibility:** WCAG 2.2 AA contrast, visible focus, keyboard-complete navigation, form labels (not only placeholders), `lang` on the document, skip link. Test with a screen-reader pass before Milestone 12 (marketing site) is called done.

**i18n:** every user-visible string from `locales/<lang>.json` (and the shared `sdk/merqli/data/messages.<lang>.json`). English has no prefix (`/`, `/pricing`); the others are `/no/...`, `/pl/...`, `/sv/...`, `/de/...`. `/en/...` and `/nb/...` answer 301. The locale id for Norwegian is `no` (URL slug); `<html lang>`, hreflang and `og:locale` say `nb`. The registry is `web/src/i18n/locales.ts`. Adding a language: add it to `locales.ts`, drop the two catalogs, add one line in `i18n/config.ts`, extend `scripts/copy_rules.yaml` (`_redirects` and the prerender need no change); `validate_locales.py` and `lint_copy.py` must pass. Dates and money formatted per locale, but provider amounts stay in their currency with an explicit code (do not silently convert except in the PLN watcher, which uses an injected rate).

**App chrome:** left nav (Overview, Providers, Events, Entitlements, Limits, Establish, Settings). Empty states explain the next action in one sentence. Tables for events and entitlements. Language switch in the header. Footer disclaimer on tax/formation pages.

## Pricing (hybrid; sold via Polar)

Prices, EUR, defined only in `config/pricing.json`. **Only plans marked `available` there are shown with a price or can be bought.** Today Free, Pro and Monitor are available. Each paid plan has one Polar checkout link, `plans.<id>.checkout_url` in the config (empty = the buy button is disabled; the links are still a TODO). Product name, price and type must match Polar exactly. Copy must say honestly what works today: Pro lists only features that exist in code, and Monitor is sold as **early access** (it is still being built; the page says so). Never claim a feature that is not built (Dodo policy).

| Plan | Price | What |
|---|---|---|
| Free | 0 | Open-source SDK + CLI (MIT), keys stay local, unlimited use |
| Pro | €39 one-time **per project** | Multi-provider setup, Freemius adapter, checkout/license templates, provider switching |
| Monitor | €12 / month (optional) | Hosted webhook monitoring, failed-payment alerts, revenue-limit watcher with email, notices when provider fees or tax rules change |

- Pro is an entitlement keyed to a **project**, granted by the Polar order webhook. Monitor follows `subscription.*` webhooks.
- Gate **web features and Pro-only templates/adapters in the hosted flow** only. Never put a license check in the open-source SDK/CLI core paths.
- Only Monitor stores provider secrets (encrypted). Free/Pro never send keys to our servers.
- No lifetime SKU in v1.

## Establishment data

Each YAML file must validate against the schema: `country`, `entity`, `currency`, `as_of`, `valid_from`, `setup`, `running`, `tax`, `vat`, `flags`, `sources[]` (`field`, `url`, `retrieved_at`, `confidence`), `next_review`. Confidence is `verified | secondary | estimate`. If `next_review` is past or `as_of` is older than 90 days, the UI/CLI must say the data may be stale. Always show `residency_mismatch` when the operator’s residence country is not the entity country.

## Compliance copy (do not soften)

User-facing: “This is information, not legal, tax, or accounting advice. Confirm figures and your situation with a qualified adviser (in Poland: a księgowa). Values can become out of date.”

## Git and quality

- Conventional Commits (`feat(dodo): ...`, `fix(webhooks): ...`).
- Tests live next to the behavior. Adapter contract tests use httpx mock transport, not the network.
- Do not commit `dist/`, `.env`, Wrangler secret values, or fixture bodies that contain live keys.

## Out of scope for v0.1

Usage-based billing UI, coupons, affiliate tracking, in-app purchases, Lemon Squeezy, a mobile app, a TypeScript SDK, automatic company formation, and legal advice.
