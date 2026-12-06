# Connect once: `merqli connect`, `test-purchase`, `golive`, `doctor`

With a **test key** in hand, one command takes you from "I have an account" to "a test event
arrives, is verified, and the entitlement is granted". A second one switches to live safely.
Everything here is Free; keys never leave your machine.

```
merqli init ──► merqli simulate            (no account needed)
      │
      ▼  you create a restricted TEST key at the provider
merqli connect <provider>
      ├─ key works?  ──────────────► refuse live keys, refuse unrestricted Stripe keys
      ├─ product + price  ─────────► found by stored id, else by marker, else created
      ├─ webhook + secret  ────────► same; secret saved locally, never printed
      └─ test event ──► listener ──► "verified", "entitlement granted"
      │
merqli test-purchase <provider>    sandbox checkout + a verified test card
      │
      ▼  the provider approves you (their review, not ours)
merqli golive <provider>           checklist, diff, typed confirmation, LIVE key
      │
merqli doctor [provider]           read-only; exit 1 on red; --badge health.svg
```

## What is automated, per provider

Generated from `sdk/merqli/match/data/providers.yaml` (`python scripts/gen_connect_docs.py`).
A step is automated **only** when the data says `yes` **and** an operations module is registered
for that provider. **No operations module ships yet** (they land with each adapter, Milestones 3-7),
so today every provider gets the manual flow: exact steps from the data file, with verified links
only. `check` means unverified and is never shown as a fact.

<!-- BEGIN GENERATED: automation table -->

| Provider | Webhook | Secret | Product | Price | Checkout | Test event API | Third-party OAuth | Go-live steps confirmed |
|---|---|---|---|---|---|---|---|---|
| Dodo Payments | `yes` | `separate_call` | `yes` | `embedded` | `yes` | `no` | `check` | `yes` |
| Paddle | `yes` | `on_create` | `yes` | `separate_call` | `yes` | `yes` | `check` | `yes` |
| Polar | `yes` | `on_create` | `yes` | `embedded` | `yes` | `no` | `yes` | `no` |
| Creem | `yes` | `on_create` | `yes` | `embedded` | `yes` | `no` | `check` | `yes` |
| Freemius | `no` | `dashboard_only` | `no` | `no` | `link_builder` | `no` | `check` | `yes` |
| Stripe | `yes` | `on_create` | `yes` | `separate_call` | `yes` | `no` | `no` | `no` |
| FastSpring | `check` | `dashboard_only` | `yes` | `check` | `yes` | `no` | `check` | `yes` |
| Gumroad | `check` | `none_unsigned` | `check` | `check` | `link_builder` | `no` | `check` | `yes` |
| PayPal | `yes` | `none_verify_via_api` | `yes` | `separate_call` | `yes` | `yes` | `check` | `yes` |
| Mollie | `yes` | `check` | `no` | `no` | `yes` | `check` | `yes` | `yes` |

<!-- END GENERATED -->

## Security model

- **Keys never come from a command-line argument.** Order: the environment or `.env` (you set it),
  `--key-stdin`, a hidden prompt. The MCP server never receives or returns a secret.
- Stored in `.env` (mode 0600, gitignored; init adds it) or, with `--store keyring`, the OS keyring
  (needs the optional `keyring` package).
- Test and live use **separate names** (`DODO_API_KEY`, `DODO_LIVE_API_KEY`, and the same for
  `_WEBHOOK_SECRET`) and are **never copied** between modes. `connect` refuses a live key; only
  `golive` handles live.
- Least privilege: the exact permission list comes from the data file. A key whose prefix is listed
  as unrestricted (Stripe `sk_`) is refused unless `--allow-unrestricted`.
- Where the data file says a provider's key prefix is `check`, Merqli cannot tell the mode from the
  key and says so; the mode then comes from the environment you configured.
- Nothing is printed or logged that contains a key or secret; a test greps captured output and logs
  for the fake secrets. Error lines carry only the exception class name.
- `golive` never sends test events, never waits for events and never charges anything.
- State (`.merqli/state.json`) holds ids and URLs only, keyed by provider and mode.

## Idempotency

Before creating, the engine checks the stored id with a read; if gone, it looks for the marker
`merqli_project=<id>` it wrote into the provider object; only then does it create. Re-running says
"Found your product from last time. Reusing it." and makes no create calls. (Providers with native
upsert, such as Creem's `external_id`, use it in their operations module.)

## The public webhook URL

`--url https://...` (a base URL gets `/billing/webhook` added). It must be public https:
localhost and private addresses are refused up front. For local work:

- If `cloudflared` is on your PATH and you are in a terminal, `connect` offers to run
  `cloudflared tunnel --url http://localhost:<port>` and reads the printed address.
- If not, it prints that one-liner. **Documented, not bundled: Merqli never installs anything.**
  Cloudflare docs: <https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/do-more-with-tunnels/trycloudflare/>
- Quick-tunnel addresses change on restart. `merqli doctor` notices (an unreachable
  `trycloudflare.com` address), and `merqli connect <provider> --update-url --url <new>` fixes it.
- Watching for the verified event only works when the events reach Merqli's listener: in tunnel
  mode, or with `--listen` when your `--url` forwards to the listener port. Otherwise that line
  says "could not watch" (unknown), and `doctor` is how you check afterwards.

## Doctor

`merqli doctor [provider] [--mode test|live] [--json] [--badge health.svg]` checks: key set, key
valid, mode matches, product exists, webhook exists/on/subscribed, public https URL, URL answers an
**unsigned empty probe** with 400/401/403 (proof signature checking is on; a 2xx is red), secret
saved, `.env` private and ignored, route present, an in-memory entitlement round trip, last
verified time. Each is `pass | warn | fail | unknown` with a one-line fix in English or Norwegian.
Checks that need provider reads are `unknown` without an operations module, never red. The badge is
a static SVG made locally.

## MCP

`merqli_connect_plan`, `merqli_doctor` and `merqli_golive_plan` (dry run) in `merqli.mcp.tools`.
Anything that writes or needs a key answers with `run_in_terminal` and the reason.

## Adding operations for a provider

1. Create `sdk/merqli/providers/<name>/connect.py` implementing `merqli.connect.ConnectOps` with
   `httpx` (take the injected `client`; never log the key). Implement exactly what the data file
   marks `yes`; for `no` or `check` raise `merqli.errors.UnsupportedError`.
2. Register it: `register_ops("<name>", factory)` where `factory(key, mode, client) -> ConnectOps`
   (the base URL for the mode is in `connect.test_env`).
3. Write `httpx.MockTransport` contract tests from the endpoint shapes in the data file's `sources`.
   `sdk/merqli/connect/fake_ops.py` is the reference implementation, and
   `test_connect.py::assert_ops_match_data` is the contract check.
4. Update the data file's `connect:` block if a fact turned out wrong, and run
   `python scripts/gen_connect_docs.py`.

## Later: OAuth

Only Polar documents a third-party "connect your account" OAuth flow (`oauth_third_party: yes`).
A generic authorization-code + PKCE helper behind `MERQLI_OAUTH=1` is **not built yet**: it needs a
Merqli OAuth app registered by the operator at the provider, so it ships disabled in a later step.
For every other provider, Merqli says it has no connect-your-account option (as far as its docs
say), so you paste a key; the safest key to create is shown with its exact permissions and the
verified keys link.
