# worker

Cloudflare Python Workers.

- `smoke/` — go/no-go smoke test for Python Workers (FastAPI + pydantic + webhooks).
- `api/` — Match & Ready API: `POST /api/match`, `POST /api/scan` (streaming). No secrets, no
  storage; URLs and answers are never logged.

The hosted backend with auth, D1 and webhooks arrives in Milestones 13-14. See
[`docs/DEPLOY.md`](../docs/DEPLOY.md).
