# Merqli

Merqli helps indie founders pick a payment provider and set it up. It is an open-source Python SDK
and CLI plus a small website at [merqli.com](https://merqli.com) (English, Norwegian, Polish,
Swedish and German). Everything listed under **What works today** is free and runs without an
account. Your provider keys stay on your machine.

Merqli is not a payment processor, and nothing here is legal, tax or accounting advice. Confirm
figures and your situation with a qualified adviser.

## What works today

| What | Where |
|---|---|
| **Provider finder.** Answer a few questions and see which payment providers take sellers like you, with sourced fees and who handles tax (Merchant of Record or not). | merqli.com/start, `merqli check` |
| **Site check.** Scan your site address for the things provider reviews look at (terms, refund policy, contact, prices, MoR clause) and get fixes. | merqli.com/start, `merqli check <url>` |
| **Setup guides** for Dodo Payments, Stripe, Freemius, Paddle, Polar and Creem, generated from the same sourced data. | merqli.com/guide |
| **Webhook verification** for Stripe, Dodo Payments, Polar (Standard Webhooks), Paddle and Freemius. Raw body, constant-time compare, timestamp tolerance. | `merqli.verify_webhook` |
| **Local tooling**: a testing provider, signed fake events, a local verified-event receiver, an entitlement store. | `merqli init`, `merqli simulate`, `merqli listen` |
| **Guided connect checklist**: the steps for a provider in test mode, then a read-only health check. You do the clicks in the provider's dashboard. | `merqli connect`, `merqli test-purchase`, `merqli golive`, `merqli doctor` |

## What does not exist yet

Be aware before you build on it:

- **No live provider adapters.** The SDK has the types, capability model and webhook verification,
  but `create_client("stripe")` and the others do not call the providers yet.
  `merqli connect` therefore gives you the manual steps; it does not create products or webhooks
  through an API.
- **No paid plans.** Pro (multi-provider setup and templates) and Monitor (hosted webhook
  monitoring) are planned, not built and not for sale. See [Roadmap](#roadmap).
- No MCP server, no Polish revenue-limit watcher and no company-formation cost data yet.

## Install and try it

Python 3.11 or newer.

```bash
git clone https://github.com/kjmersland-wq/merqli.git
cd merqli
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
merqli --help
merqli check --help
```

Verify a webhook (always pass the **raw request bytes**; the default timestamp tolerance is 300 s;
Freemius signs only the body, so dedupe on `event.idempotency_key`):

```python
from merqli import verify_webhook

event = verify_webhook("stripe", raw_body_bytes, request_headers, endpoint_secret)
```

Test a handler without a provider account with `merqli.testing.sign_webhook` and
`TestingProvider`. Blocking code (Django, Flask): `from merqli import sync`.

## Layout

| Path | What |
|---|---|
| `sdk/merqli/` | Python package and the `merqli` CLI; tests in `sdk/tests/` |
| `web/` | Vite + React + TypeScript site (Cloudflare Workers static assets), prerendered |
| `worker/api/` | Python Worker `merqli-api`: the live site scan behind merqli.com/start |
| `config/pricing.json` | Planned plans and prices; only plans marked `available` are shown with a price |
| `locales/`, `sdk/merqli/data/` | Copy in five languages (`en`, `no`, `pl`, `sv`, `de`) |
| `docs/` | Design notes, deploy guide, milestones, copy rules |

## Develop

```bash
ruff check . && ruff format --check .
mypy sdk
pytest
python scripts/lint_copy.py && python scripts/validate_locales.py --locales-dir locales
cd web && npm ci && npm run dev      # http://localhost:5173
npm test && npm run build && npm run a11y
```

Project rules are in [`CLAUDE.md`](CLAUDE.md). Languages: [`docs/I18N.md`](docs/I18N.md). Deploying:
[`docs/DEPLOY.md`](docs/DEPLOY.md).

## Roadmap

Free forever: the open-source SDK and CLI, the finder, the site check and the guides.

Planned, in order (details in [`docs/MILESTONES.md`](docs/MILESTONES.md)):

1. Provider adapters: Dodo Payments, Stripe, Freemius, Paddle, Polar.
2. `merqli connect` creating products, prices and webhooks through the provider APIs.
3. An MCP server exposing the same functions as the CLI.
4. Polish revenue-limit watcher and sourced company-formation costs.
5. **Pro** (one-time, per project) and **Monitor** (optional subscription), sold through Dodo
   Payments as Merchant of Record. Not on sale yet; there is a waitlist on the pricing page.

## Who is behind it

Merqli is built and run by Kjell Mersland, a private individual in Gąbin, Poland. Questions:
hello@merqli.com. Help: support@merqli.com.

## Licence

[MIT](LICENSE), copyright 2026 Kjell Mersland.
