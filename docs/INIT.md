# merqli init, simulate and listen

"Prepare offline, connect once." You get a working billing integration in your own project and can
exercise it locally before you have any provider account. No network is needed.

```bash
merqli init --dry-run     # print what it would do
merqli init               # write it (asks three short questions; --yes takes the defaults)
merqli simulate --list    # the scenarios
merqli simulate all       # fire signed fake events at your webhook route
merqli listen             # optional: a local receiver that shows each event
```

## What `init` does

1. **Detects the framework** from files only: `manage.py` (Django), then `fastapi`, `flask` in
   `pyproject.toml`, `requirements*.txt`, `Pipfile`, `setup.*`, or an import in a `.py` file at the
   top level or one folder down. If several are found it asks once (`--framework` skips the
   question). If none: the framework-free core is generated and a note explains how to call
   `handle_webhook(raw_body, headers)` from your own route. The package manager (uv, poetry, pip)
   is only used to print the right install line.
2. **Asks three questions** (defaults in brackets, `--yes` skips): who handles tax, provider
   (Merchant of Record) or merchant [provider]; one_time, subscription or both [both]; license keys
   [no]. Plain prompts, not an arrow-key picker. Answers are saved in `.merqli/answers.json` and
   reused next time.
3. **Writes the files below.** Re-running changes nothing. Files you edited are kept; `--force`
   overwrites them. `.env` is never overwritten: init only adds `MERQLI_PROVIDER` and a freshly
   generated local `MERQLI_WEBHOOK_SECRET` when they are missing (file mode 0600).

### Generated tree (FastAPI)

```
.env                       local test secret, gitignored (never commit)
.env.example               variable names only; real values never
.gitignore                 gets .env and merqli_billing.db
.merqli/answers.json       your three answers
.merqli/state.json         project id, provider, mode, framework, webhook path, port (no secrets)
COMPLIANCE.md              notes for Merchant of Record vs. you as seller, with the disclaimer
billing/__init__.py
billing/settings.py        provider, secret and database path (environment first, then .env)
billing/webhook.py         verify the raw body, apply the event, answer 200 / 400 / 500
billing/checkout.py        start a checkout (the testing provider just returns your success URL)
billing/entitlements.py    wires merqli.entitlements (SQLite, idempotent per event)
billing/routes.py          FastAPI router: POST /billing/webhook, GET /billing/checkout
billing/gate.py            require_entitlement("pro", get_customer_id=...)
```

Flask generates `routes.py` (a Blueprint) and `gate.py` (a decorator). Django generates `views.py`,
`urls.py` and `gate.py`. Nothing edits your own files; the "what now" lines tell you the one line to
add (`app.include_router(router)`, `app.register_blueprint(billing_bp)`, or
`path("", include("billing.urls"))`).

### Behaviour you can rely on

- The webhook reads the **raw body**, verifies with the provider's real scheme (constant-time
  compare, 300 s timestamp tolerance), answers 400 on a bad signature without saying why, and
  answers `{"ok": true, "effect": "..."}` otherwise.
- Entitlements are **idempotent** by event idempotency key; a replay answers `duplicate`.
  `refund.created` revokes what that purchase granted. `subscription.*` follows the status;
  cancel-at-period-end keeps access to the period end; `canceled` is terminal; events older than
  the last one seen for a subscription are `ignored`.
- `require_entitlement` has **no default** way to find the customer: you pass `get_customer_id`.
- Env variable names for real providers (`DODO_API_KEY`, `DODO_WEBHOOK_SECRET`, ...) are
  **Merqli's convention**, not the providers' own names. `merqli connect` (2.5c) fills them in.

### The testing provider and its event format

Real provider payload mappers arrive with the adapters (Milestones 3-7). Until then the receiver
and `simulate` speak a small neutral JSON format (`merqli.testing_events`), signed with the **real**
scheme of a real provider (default Standard Webhooks, as Dodo and Polar use it), so your
verification path is exercised for real. Change the scheme with `MERQLI_TESTING_SCHEME` and
`merqli simulate --scheme`. With a real `MERQLI_PROVIDER`, events from that provider parse as
`unknown` (and change nothing) until its adapter is installed.

## `merqli simulate`

`merqli simulate [scenario|all] [--url URL] [--scheme S]`. The URL defaults to the webhook route in
`.merqli/state.json` (`http://127.0.0.1:8000/billing/webhook` for FastAPI). Scenarios: `purchase`,
`subscription` (create, renew, past due, cancel at period end, cancel), `refund`, `license`,
`bad-signature` (must be rejected), `replay` (must not grant twice), `out-of-order`. Output is a
checklist: `ok`, `FAIL`, or `?` when the receiver did not say what it did (the generated route
always does). Exit code 1 if anything failed, 2 if it could not run.

## `merqli listen`

A receiver on `127.0.0.1` only (default port 8787) for when no app is running. It prints one line per
event: time, `signature ok` or `signature FAILED`, the normalized type, ids and the entitlement
effect (computed in memory, nothing is stored). It never prints bodies, secrets or full emails
(`a***@example.com`). Point `simulate --url http://127.0.0.1:8787/` at it.

## Language

CLI help and messages follow `LANG` (`en`, `no`/`nb`/`nn`, `pl`, `sv`, `de`) and fall back to English.

## MCP

`merqli.mcp.tools` has `merqli_init_plan`, `merqli_simulate` and `merqli_listen_status`: thin
wrappers over `merqli.core.offline`, returning plain data without secrets or file bodies. The server
that registers them is Milestone 9.

## Adding or changing a template

Templates are plain files in `sdk/merqli/init/templates/<framework>/billing/*.py.tmpl`, with shared
ones in `common/`. They get `{{BILLING}}`, `{{SOR}}` and `{{WEBHOOK_PATH}}` substituted and nothing
else, and import nothing beyond `merqli` and the framework. To add a framework: add its folder with
the routes and gate, add its name to `FRAMEWORKS` and `PORTS` in `merqli/init/__init__.py` and
`merqli/init/detect.py`, then extend `sdk/tests/test_init.py` with a test-client poster; the shared
tests then lint the output and run every simulate scenario against it. Regenerate the golden file
with `MERQLI_UPDATE_GOLDEN=1 pytest sdk/tests/test_init.py` and review the diff.
