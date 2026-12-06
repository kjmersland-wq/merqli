# Deploying Merqli on Cloudflare

Status: prepared, **not deployed**. Nothing here needs an API token from you; you log in on your own
machine. Checked against the Cloudflare docs on 2026-12-06.

## Part A. Web app on Cloudflare Pages

### What the repo already provides

| Setting | Value |
|---|---|
| Framework preset | None (or Vite; same result) |
| Root directory | `web` |
| Build command | `npm run build` (runs `tsc --noEmit && vite build`) |
| Build output directory | `dist` (relative to the root directory) |
| Node version | `22.23.4`, pinned by `web/.node-version` and `.node-version` (the v3 build image default is also 22.x) |
| SPA fallback | Built in. Pages serves `/index.html` for unknown paths as long as there is **no** top-level `404.html`, so `/en/...` and `/nb/...` deep links work. `web/public/404.html` must therefore never exist (a test enforces it). |
| Redirects | `web/public/_redirects`: `/` goes to `/en` (302). |
| Headers | `web/public/_headers`: CSP, `X-Frame-Options`, `nosniff`, HSTS, referrer and permissions policies, immutable caching for `/assets/*`, `X-Robots-Tag: noindex` on `*.pages.dev`. |

The site reads `config/pricing.json` and `locales/` from outside `web/`. That is fine: Pages clones
the whole repository, and "Root directory" only changes where commands run.

The CSP allows exactly one inline script (the theme bootstrap in `index.html`) by hash.
`sdk/tests/test_pages_config.py` fails if `index.html` and `_headers` drift apart; if you edit that
script, update the `sha256-` value in `_headers`.

Local check (done): `wrangler pages dev web/dist` returned 200 for `/nb/pricing`, 302 for `/`, all
security headers, and no console errors in Chromium.

### Connect the repo (click by click)

1. Open <https://dash.cloudflare.com> and sign in.
2. Left sidebar: **Workers & Pages**.
3. Click **Create application**, then the **Pages** tab, then **Import an existing Git repository**.
4. Click **Connect GitHub**. In the GitHub window choose the account `kjmersland-wq`, pick
   **Only select repositories**, select `merqli`, and click **Install & Authorize**.
5. Back in Cloudflare, select `kjmersland-wq/merqli` and click **Begin setup**.
6. **Project name:** `merqli`. This gives you `merqli.pages.dev`. The name cannot be changed later.
7. **Production branch:** `main`.
8. Build settings: framework preset **None**, build command `npm run build`, build output directory
   `dist`, and under **Root directory (advanced)** enter `web`.
9. Optional but recommended: under **Environment variables (advanced)** add `NODE_VERSION` =
   `22.23.4` (the `.node-version` file already does this; the variable just makes it visible).
10. Click **Save and Deploy**. The first build takes about a minute.
11. Open **Settings > Builds** for the project and confirm **Branch deployments** is set to
    **All non-production branches** (that is the default). Every other branch and pull request then
    gets its own preview URL, `<branch>.merqli.pages.dev`.
12. Do **not** add a custom domain. `merqli.com` is attached in Milestone 12.

Cloudflare's current Vite guide uses the same build command and output directory. Cloudflare also
documents Workers static assets as the alternative to Pages; we use Pages as requested.

## Part B. Python Workers smoke test

Lives in `worker/smoke/` (CLAUDE.md names the directory `worker/`).

- `src/app.py`: FastAPI app. `GET /health`; `POST /webhooks/{stripe|standard|paddle|freemius}`
  (`?provider=polar` for the Standard Webhooks scheme) verifies against the **raw body** with
  `merqli.webhooks` and returns `{provider, type, idempotency_key, event_id}`; `GET /selftest`
  (only when `SELFTEST=1`) signs with `merqli.testing` and verifies inside the Worker.
- `src/main.py`: `Default = asgi.entrypoint(app)`.
- `pyproject.toml` (dependencies: fastapi, pydantic, httpx, merqli from the repo path) and
  `wrangler.jsonc` (`python_workers` flag, compatibility date 2026-12-06).
- `smoke_test.py`: black-box test with timings that signs events with `sign_webhook`, covering
  valid, tampered and expired cases for all four schemes (and Polar).
- Secrets: `.dev.vars` locally (gitignored; copy `.dev.vars.example`), `wrangler secret put` when
  deployed. Nothing secret is in `wrangler.jsonc`.

### Run it on your machine

Requirements: Node 22, and `uv` **0.13.4 or newer** (`pywrangler` refuses older versions).

```bash
git clone https://github.com/kjmersland-wq/merqli.git && cd merqli/worker/smoke
cp .dev.vars.example .dev.vars
uvx --from workers-py pywrangler sync        # resolves Pyodide wheels into src/vendor
uvx --from workers-py pywrangler dev         # serves http://localhost:8787
# second terminal:
uv run --with httpx --with-editable ../.. python smoke_test.py
```

Cold start: the script prints the first-request time (includes Pyodide boot) and the warm time.
Bundle size: `uvx --from workers-py pywrangler deploy --dry-run --outdir /tmp/bundle && du -sh /tmp/bundle`.
Then paste me the output of both.

### Deploy it yourself

```bash
cd merqli/worker/smoke
npx wrangler login                                   # opens the browser; you approve there
uvx --from workers-py pywrangler deploy              # runs sync first, then deploys
npx wrangler secret put STRIPE_WEBHOOK_SECRET
npx wrangler secret put STANDARD_WEBHOOK_SECRET
npx wrangler secret put PADDLE_WEBHOOK_SECRET
npx wrangler secret put FREEMIUS_SECRET
curl https://merqli-smoke.<your-subdomain>.workers.dev/health
```

Use throwaway secrets for the smoke Worker. To test the deployed Worker, point `smoke_test.py` at its
URL with the same secrets in `.dev.vars`. Delete the Worker afterwards
(`npx wrangler delete merqli-smoke`).

### What I could and could not verify

Verified here:
- The FastAPI app behaves correctly under CPython: all four schemes (plus Polar) accept valid
  signed events and reject tampered and expired ones with 401; a missing secret gives 500; secrets
  never appear in responses (`sdk/tests/test_worker_smoke_app.py`).
- `pywrangler` installs and runs, and the project layout and config follow the current docs.

**Not verified: the Pyodide run.** The sandbox blocks the hosts the tooling needs
(`index.pyodide.org` for wheel resolution and `pyodide-capnp-bin.edgeworker.net`, which workerd
downloads the Python runtime from), and your computer was not connected to this session. I did not
work around the network policy. So **cold-start time, bundle size and any package that fails under
Pyodide are unmeasured**; I am not guessing numbers.

Risks to look at first when you run it:
1. **`merqli` pulls in `typer` and `httpx`.** Neither is needed for webhooks. `typer` is only for
   the CLI; if `pywrangler sync` fails on it, make the CLI deps an extra.
2. **`pydantic-core` is compiled.** Cloudflare lists Pydantic as an easy install, but the docs say
   WebAssembly support is early and some packages lack Pyodide wheels. This is the most likely
   failure.
3. **Outbound HTTP from adapters (Milestones 3-7).** The docs do not describe `httpx` under
   Python Workers. Adapters may need a transport built on the Workers `fetch`. The smoke test does
   not exercise outbound calls; that needs a follow-up check before the hosted backend.
4. **Startup limit:** the Worker's global scope must start within 1 second, and the size limit is
   64 MiB uncompressed. Cloudflare snapshots memory after the top-level imports at deploy time to
   cut cold starts, but gives no numbers.

## Go/no-go verdict

**Provisional: not decided. I cannot give a go or no-go from this sandbox.**

Decision rule once you have run it:
- **GO** if `pywrangler sync` and `dev` succeed with fastapi, pydantic and merqli, `smoke_test.py`
  passes every check, `pywrangler deploy` is accepted, the cold start is under about 2 s and warm
  requests are well under 100 ms.
- **NO-GO** if any of these fail: `sync` cannot resolve pydantic or merqli's dependencies; the
  deploy fails the 1 s startup or 64 MiB check; or the Worker cannot make outbound HTTPS calls with
  the HTTP client the adapters use.

The hosted backend is not needed until Milestone 13, and Milestones 3-12 do not depend on it, so
this does not block the next milestone.

### Fallback if it is a no-go: a small VPS behind Cloudflare

Run the same FastAPI app (it is plain ASGI) with `uvicorn` behind Caddy on one small VPS, with the
domain proxied through Cloudflare (TLS, WAF, caching of the static site stays on Pages). Use
Cloudflare D1 only if the app stays on Workers; on a VPS use SQLite or Postgres on the box.

| Item | Rough cost |
|---|---|
| Hetzner Cloud CX23 (2 vCPU, 4 GB, 40 GB), EU | about EUR 5.49/month, plus EUR 0.50 for IPv4, excluding VAT (prices from 15 June 2026) |
| Cloudflare proxy, DNS, Pages | free plan |
| Backups (optional) | roughly 20% of the server price |

Caveats: reports in autumn 2026 say the CX line was often unavailable to order, so check
availability and consider the CAX ARM plans (about EUR 5.99/month). Prices change; confirm on
Hetzner's site before ordering. A VPS means you patch the OS and keep it running yourself, which is
the main cost of this option, and you would not get Workers' per-request isolation. No money is
spent by this repo.
