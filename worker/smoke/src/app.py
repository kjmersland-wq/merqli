"""FastAPI app for the smoke test. Free of Workers-only imports so it also runs under pytest."""

from __future__ import annotations

import sys
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel

import merqli
from merqli.errors import WebhookError
from merqli.webhooks import verify_freemius, verify_paddle, verify_standard_webhook, verify_stripe

SECRET_NAMES = {
    "stripe": "STRIPE_WEBHOOK_SECRET",
    "standard": "STANDARD_WEBHOOK_SECRET",
    "paddle": "PADDLE_WEBHOOK_SECRET",
    "freemius": "FREEMIUS_SECRET",
}

app = FastAPI(title="merqli worker smoke test", docs_url=None, redoc_url=None, openapi_url=None)


class Verified(BaseModel):
    scheme: str
    provider: str
    type: str
    idempotency_key: str
    event_id: str | None


def _env(request: Request) -> Any:
    """Worker env (secrets and vars). Tests may set ``app.state.env`` instead."""
    return getattr(request.app.state, "env", None) or request.scope.get("env")


def _secret(request: Request, scheme: str) -> str:
    value = getattr(_env(request), SECRET_NAMES[scheme], None)
    if not value:
        raise HTTPException(status_code=500, detail="webhook secret not configured")
    return str(value)


@app.get("/health")
async def health() -> dict[str, Any]:
    return {"ok": True, "merqli": merqli.__version__, "python": sys.version.split()[0]}


def _verify(scheme: str, body: bytes, headers: dict[str, str], secret: str, provider: str) -> Any:
    if scheme == "stripe":
        return verify_stripe(body, headers, secret)
    if scheme == "paddle":
        return verify_paddle(body, headers, secret)
    if scheme == "freemius":
        return verify_freemius(body, headers, secret)
    if provider not in ("dodo", "polar"):
        raise HTTPException(status_code=400, detail="provider must be dodo or polar")
    return verify_standard_webhook(
        body,
        headers,
        secret,
        provider=provider,  # type: ignore[arg-type]
        legacy_key_fallback=provider == "polar",
    )


@app.post("/webhooks/{scheme}", response_model=Verified)
async def webhook(scheme: str, request: Request, provider: str = "dodo") -> Verified:
    if scheme not in SECRET_NAMES:
        raise HTTPException(status_code=404, detail="unknown scheme")
    secret = _secret(request, scheme)
    body = await request.body()  # raw bytes, never request.json()
    try:
        event = _verify(scheme, body, dict(request.headers), secret, provider)
    except WebhookError as exc:
        raise HTTPException(status_code=exc.status_code or 400, detail=str(exc)) from None
    return Verified(
        scheme=scheme,
        provider=event.provider,
        type=event.type,
        idempotency_key=event.idempotency_key,
        event_id=event.id,
    )


@app.get("/selftest")
async def selftest(request: Request) -> dict[str, Any]:
    """Sign with merqli.testing and verify inside the Worker (enabled with SELFTEST=1)."""
    if str(getattr(_env(request), "SELFTEST", "0")) != "1":
        raise HTTPException(status_code=404, detail="disabled")
    from merqli.testing import TestingProvider, sign_webhook

    payload = {"id": "evt_selftest", "event_id": "evt_selftest", "type": "selftest"}
    signers = {"stripe": "stripe", "standard": "dodo", "paddle": "paddle", "freemius": "freemius"}
    results: dict[str, str] = {}
    for scheme, signer in signers.items():
        secret = _secret(request, scheme)
        signed = sign_webhook(signer, payload, secret)  # type: ignore[arg-type]
        event = _verify(scheme, signed.body, signed.headers, secret, "dodo")
        results[scheme] = event.idempotency_key
    results["testing_provider"] = TestingProvider(seed=1).name
    return results
