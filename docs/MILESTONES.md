# Milestones (current plan)

This file supersedes the pricing, provider and milestone sections of `MASTER_PROMPT.md`. Work one milestone at a time; run the verify checklist, commit, stop.

## Business model (hybrid)

| Plan | Planned price | What |
|---|---|---|
| Free | €0 | Open-source SDK + CLI (MIT). Keys stay local. |
| Pro | €39 one-time **per project** | Multi-provider setup, Freemius adapter, checkout/license templates, provider switching. |
| Monitor | €7/mo (optional) | Hosted webhook monitoring, failed-payment alerts, revenue-limit watcher with email, notices when provider fees or tax rules change. |

No lifetime plan in v1. Prices live in `config/pricing.json` only. **Only Free is on sale today; Pro and Monitor are `coming_soon` until they are built** (milestones 3-8 and 14-16), shown with no price and no buy button. Merqli will be sold via Dodo Payments (Merchant of Record).

## Providers

Order: **Dodo, Stripe, Freemius, Paddle, Polar.** No Lemon Squeezy (shutting down March 2027).
Paddle is first-class: Merchant of Record, 5% + $0.50, Paddle.js checkout on the merchant's own domain, strict seller review.

## Connection model

Users connect with their own API keys (prefer restricted keys) or OAuth where supported (Stripe). The CLI creates products/prices, registers the webhook endpoint via the provider API, writes `.env` and generates handler code. In Free/Pro mode keys stay local and never pass through our servers. Only Monitor stores secrets, encrypted.

## Plan

| # | Milestone | Status |
|---|---|---|
| 0 | Scaffold and design shell | done |
| 1 | SDK types | done |
| 2 | Webhook crypto + testing provider (Stripe, Standard Webhooks, Freemius, Paddle) | done |
| 2.5a | **Match & Ready** + provider `connect:` data + voice rules and copy lint | done (Worker run unverified) |
| 2.5b | `merqli init`, `simulate`, `listen`, MCP tool functions ([`INIT.md`](INIT.md)) | done |
| 2.5c | Connect engine: `connect`, `test-purchase`, `golive`, `doctor` ([`CONNECT.md`](CONNECT.md)); provider operations land with the adapters | done (engine + fake provider; no real provider operations yet) |
| 2.5e | Who handles tax? (`tax_handling`, advice, explainer), FastSpring/Gumroad/PayPal/Mollie, weekly provider rules watcher, per-provider freshness | done |
| 2.7 | Site ready for payment-provider review: custom domain, SEO, prerender, refund and contact pages | done |
| 2.5d | Website guide `/{lang}/guide[/provider]` (six providers, generated from `providers.yaml`; copy as prompt; progress in the browser; axe check in CI) | done |
| 3 | Dodo adapter | |
| 4 | Stripe adapter (restricted keys + OAuth Connect) | |
| 5 | Freemius adapter | |
| 6 | Paddle adapter | |
| 7 | Polar adapter | |
| 8 | CLI: `init`, `connect`, create product/price, register webhook, write `.env`, generate handler | |
| 9 | **MCP server**: same core functions as the CLI, no duplicated logic; works in Claude Code, Cursor, Windsurf, Codex; Claude Code install docs | |
| 10 | Polish cap watcher (library + CLI + MCP tool) | |
| 11 | Establishment data + CLI | |
| 12 | Marketing site (full pricing table, docs index) | |
| 13 | Auth and dashboard shell | |
| 14 | Monitor: encrypted provider connections + hosted webhooks | |
| 15 | Hosted watcher + establishment calculator | |
| 16 | Bill Merqli via Dodo (Pro per project, Monitor subscription, entitlements, portal) | |
| 17 | CI, security pass, launch checklist | |

### Milestone 2.5a — Match & Ready (detail)

Free tier, permanently, no sign-up, no usage limits beyond an abuse rate limit. Two separate scores, never mixed: **Fit** (answers + provider data) and **Readiness** (URL scan). A URL never decides fit. Provider rules live only in `sdk/merqli/match/data/providers.yaml` (every rule has a source and `verified_at`); code has no provider-specific branches. Surfaces: `merqli.match`, `merqli.scan`, `merqli check`, `/{lang}/start`, `worker/api/`. Algorithm, data file and honesty rules: [`docs/MATCH.md`](MATCH.md).

### Milestone 12 — Marketing site (SEO detail)

The base template has **no `<link rel="canonical">`** for now: one site-wide canonical would make `/nb` look like a duplicate of the root (`og:url` stays `https://merqli.com`). In this milestone:

- Prerender every public page (`/en/...`, `/nb/...`) so each has its own static HTML head.
- Per-language canonical URLs: each page's canonical points at itself (e.g. `https://merqli.com/nb/pricing`), never at the root or another language.
- `hreflang` alternates on every page: `en`, `nb` and `x-default` (default = `/en`), reciprocal across the language pair.
- Per-page `og:url`, title and description; sitemap listing both languages.
- Also here: fix the mobile header (nav currently wraps to a second row under 400 px) and run the screen-reader pass from CLAUDE.md.

### Milestone 9 — MCP server (detail)

Expose as MCP tools: connect provider, create product/price, register webhook, generate handler, check status, switch provider, check revenue limit. Implemented as a thin layer over the same functions the CLI calls (a shared `merqli.core` module); CLI and MCP must not contain separate business logic. Secrets are read from the local environment and never returned in tool output. Ship install instructions for Claude Code (`claude mcp add ...`) and config snippets for Cursor, Windsurf and Codex.

### Entitlement note for Milestone 16

Pro is per project: the entitlement is keyed to a project, not a workspace. Dodo one-time payment webhooks grant it; Monitor follows `subscription.*` webhooks. The open-source SDK/CLI is never gated by a license key.

- i18n (branch `feat/i18n-5-languages`): English at the site root, `/no`, `/pl`, `/sv`, `/de`, language dropdown, hreflang for five languages, Python SDK/CLI languages; see [`I18N.md`](I18N.md).
