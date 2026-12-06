# Merqli

Open-source Python billing SDK and CLI for indie founders, plus a small web app. One Python API over Dodo Payments, Paddle, Polar, Freemius and Stripe; Merchant-of-Record explained; sourced establishment costs; a Polish quarterly revenue-cap watcher.

> Status: **Milestone 2** (SDK types, webhook verification, testing provider; no live adapters yet). Merqli is a placeholder brand. Not a payment processor. Not legal, tax or accounting advice. See [`CLAUDE.md`](CLAUDE.md) for the project rules and [`docs/MASTER_PROMPT.md`](docs/MASTER_PROMPT.md) for the roadmap.

## Layout

| Path | What |
|---|---|
| `sdk/merqli/` | Python package and `merqli` CLI; tests in `sdk/tests/` |
| `web/` | Vite + React + TypeScript site (Cloudflare Pages) |
| `worker/` | Cloudflare Python Worker (later milestone) |
| `data/establishments/` | Establishment data (later milestone) |
| `locales/` | UI strings: `en.json`, `nb.json` |

## Develop

Python (3.11+):

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
ruff check . && ruff format --check .
mypy sdk
pytest
merqli version
```

Web (Node 20+):

```bash
cd web
npm install
npm run dev      # http://localhost:5173  (redirects to /en)
npm run build
```

Routes: `/en` and `/nb` for Home, Pricing, Docs, Design (living style guide) and `app/signin` (stub).

## Adding a language

Add `locales/<code>.json` with the same keys as `en.json`, then add one line to `web/src/i18n/config.ts`. `pytest` fails if keys differ.

## Webhooks (SDK)

```python
from merqli import verify_webhook

event = verify_webhook("stripe", raw_body_bytes, request_headers, endpoint_secret)
```

Always pass the **raw request bytes**. Default timestamp tolerance is 300 s; Freemius signs the body
only, so dedupe on `event.idempotency_key`. Test handlers without a sandbox account using
`merqli.testing.sign_webhook` and `TestingProvider`. Blocking code (Django, Flask): `from merqli import sync`.
