# CLAUDE.md — Merqli project constitution

> Placeholder brand: **Merqli**. If the name changes, rename package, CLI, UI strings and docs in one dedicated change.
> This file wins over any later instruction unless the owner explicitly overrides it.

## What this is

Open-source Python billing SDK + CLI and a small web app for indie founders. One Python API over Stripe, Dodo Payments, Freemius, Polar and Paddle. Explains Merchant of Record (MoR) vs processor, shows sourced and dated establishment costs, and watches the Polish *działalność nierejestrowana* quarterly revenue cap.

It is **not** a payment processor, a tax authority, or legal/accounting advice. Every tax or establishment surface shows a short disclaimer, an `as_of` date and a source URL.

## Working rules

1. One milestone at a time. Run its verify checklist, commit, then stop and wait.
2. Tests ship with the feature. No placeholders that pretend to work.
3. Uncertain about tax or Polish law: show a disclaimer and write `TODO(accountant)`. Never invent a rule.
4. Never register domains, create paid accounts or spend money.
5. Conventional Commits (`feat:`, `fix:`, `chore:`, `docs:`, `test:`, `refactor:`).
6. If Python Workers block a milestone, fall back to a TypeScript Hono Worker for the HTTP edge only, and say so.

## Repository layout

| Path | Purpose |
|---|---|
| `sdk/` | Python package `merqli` (SDK + `merqli` CLI via typer). Source in `sdk/src/merqli`. |
| `web/` | Vite + React + TypeScript, deployed to Cloudflare Pages. |
| `worker/` | Cloudflare Python Worker (API + webhooks). Stub until Milestone 10. |
| `data/establishments/` | YAML per country + entity (Milestone 7). |
| `locales/` | `en.json`, `nb.json` (later `pl.json`). Single source for UI strings. |
| `docs/` | Docs and the original master prompt. |

## SDK conventions

- Python 3.11+, hatchling, httpx, pydantic v2, typer, pytest, ruff, mypy (strict).
- Thin httpx adapters; official SDKs are never required runtime dependencies.
- Money is **integer minor units** plus lowercase ISO currency. Never float. FX rates are `Decimal`.
- Amounts: `gross`, `tax_collected`, `fee`, `net`, `payout_amount`, `payout_currency`, `fx_rate`.
- Subscription status: `incomplete | trialing | active | past_due | unpaid | paused | canceled`. `canceled` is terminal only. Scheduled cancel is `cancel_at_period_end=True` with status unchanged.
- `Capabilities` flags; unsupported features **raise**, never silently drop.
- `seller_of_record`: `"provider"` (MoR) or `"merchant"`. Tax hooks and invoice guidance only in `merchant` mode.
- Webhooks: standalone `verify_webhook` / `parse_webhook`; raw body only; constant-time compare; 300 s default timestamp tolerance; every event has an `idempotency_key` (`{provider}:{id}` or SHA-256 of raw body). Unknown events become `unknown`, never throw. Provider payload kept untouched in `raw`.
- Never block the open-source SDK/CLI behind a license key.

### Provider status mapping

Documented here as each adapter lands (Dodo: Milestone 3, Stripe/Freemius: Milestone 4). Empty until then.

## Security (non-negotiable)

- Never commit secrets; never log secrets or raw license keys.
- Provider keys and webhook secrets are encrypted at rest (`ciphertext`, `kid`, `alg`), key from Workers Secrets.
- Webhooks: read raw body once, verify, then parse; 401 on failure; dedupe on `idempotency_key`.
- Auth: magic link, httpOnly + secure + SameSite cookies. CSP, rate limits, no open CORS.

## Web conventions

- Vite + React + TypeScript. No component library; small internal design system below.
- i18n: flat-key JSON in `locales/`, routes `/en/...` and `/nb/...` (default `en`). Adding Polish = add `pl.json` + one entry in `web/src/i18n/config.ts`. English is the source; every key must exist in every locale (enforced by a test).
- No lorem ipsum, no fake testimonials, no invented numbers on final screens.

### Design system

Boringly clear, premium, professional. One accent colour, generous whitespace, restrained shadows.

- **Tokens** live in `web/src/styles/tokens.css` as CSS variables; light is default, dark via `[data-theme="dark"]`. Theme choice: `light | dark | system`, persisted in `localStorage`.
- **Type:** system UI stack for text, system mono for code. Scale 12/14/16/18/22/28/40/56. Body 16/1.6. Headings tight (1.15), weight 650.
- **Spacing:** 4 px base: 4, 8, 12, 16, 24, 32, 48, 64, 96.
- **Radius:** 6 / 10 / 16. **Max content width:** 1120 px.
- **Colour roles:** `bg`, `surface`, `surface-2`, `text`, `text-muted`, `border`, `accent`, `accent-contrast`, `success`, `warning`, `danger`. Text/background pairs meet WCAG AA.
- Responsive down to 360 px. Visible focus rings. Respect `prefers-reduced-motion`.

## Compliance copy

Standard disclaimer (EN): "Merqli is software, not legal, tax or accounting advice. Figures are dated and sourced; confirm with a qualified accountant before relying on them."
