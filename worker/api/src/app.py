"""Match & Ready API. Free of Workers-only imports so it also runs under pytest.

Privacy: URLs and answers are processed in memory and never logged or stored.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from merqli.core.check import build_report
from merqli.errors import WebhookError
from merqli.match import Answers, Recommendation, recommend
from merqli.scan import scan_stream
from merqli.webhooks import verify_webhook

app = FastAPI(title="merqli match api", docs_url=None, redoc_url=None, openapi_url=None)

RETRY_AFTER_SECONDS = 10


class ScanRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    answers: Answers | None = None
    """When given, a final ``report`` event carries readiness and fixes for those answers."""


def _env(request: Request) -> Any:
    """Worker env (vars and bindings). Tests set ``app.state.env`` instead."""
    return getattr(request.app.state, "env", None) or request.scope.get("env")


def _setting(request: Request, name: str, default: str = "") -> str:
    return str(getattr(_env(request), name, None) or default)


def _allowed_origins(request: Request) -> set[str]:
    return {o.strip() for o in _setting(request, "ALLOWED_ORIGINS").split(",") if o.strip()}


def _cors_headers(origin: str) -> dict[str, str]:
    return {
        "access-control-allow-origin": origin,
        "access-control-allow-methods": "POST, GET, OPTIONS",
        "access-control-allow-headers": "content-type",
        "access-control-max-age": "600",
        "vary": "Origin",
    }


@app.middleware("http")
async def origin_lock(request: Request, call_next: Any) -> Response:
    """CORS locked to our own origins; a browser request from anywhere else is refused."""
    origin = request.headers.get("origin")
    if origin is None:
        return await call_next(request)  # not a browser cross-origin call (curl, server to server)
    if origin not in _allowed_origins(request):
        return JSONResponse({"error": "origin_not_allowed"}, status_code=403)
    if request.method == "OPTIONS":
        return Response(status_code=204, headers=_cors_headers(origin))
    response: Response = await call_next(request)
    for key, value in _cors_headers(origin).items():
        response.headers[key] = value
    return response


def _to_js(value: dict[str, str]) -> object:
    """Binding methods take a JS object. Convert under Pyodide; pass through on CPython."""
    try:
        from js import Object  # type: ignore[import-not-found,unused-ignore]
        from pyodide.ffi import to_js  # type: ignore[import-not-found,unused-ignore]

        return to_js(value, dict_converter=Object.fromEntries)
    except ImportError:
        return value


async def _rate_limited(request: Request) -> bool:
    """True when this client is over its limit, or when the limiter cannot be used.

    Fails closed in production: a missing or failing ``SCAN_LIMITER`` refuses the scan (429) rather
    than running unlimited. Outside production a missing binding is allowed (local dev, tests).
    """
    production = _setting(request, "ENVIRONMENT", "production") == "production"
    limiter = getattr(_env(request), "SCAN_LIMITER", None)
    if limiter is None:
        return production
    ip = request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "")
    try:
        outcome = limiter.limit(_to_js({"key": ip}))
        if hasattr(outcome, "__await__"):
            outcome = await outcome
        return not bool(getattr(outcome, "success", outcome))
    except Exception:
        return production


@app.get("/health")
@app.get("/api/health")
async def health() -> dict[str, bool]:
    return {"ok": True}


@app.post("/webhooks/dodo")
async def dodo_webhook(request: Request) -> JSONResponse:
    """Receive and verify a Dodo Payments webhook (Standard Webhooks, raw body).

    The signing secret is the Worker secret ``DODO_WEBHOOK_SECRET`` (``wrangler secret put``).
    2xx means verified and accepted; Dodo retries anything else. Nothing is stored yet (no D1
    until Milestone 14): only the event type and id are logged, never the body or the secret.
    """
    secret = _setting(request, "DODO_WEBHOOK_SECRET")
    if not secret:
        return JSONResponse({"error": "webhook_not_configured"}, status_code=503)
    body = await request.body()
    try:
        event = verify_webhook("dodo", body, request.headers, secret)
    except WebhookError:
        return JSONResponse({"error": "invalid_webhook"}, status_code=400)
    print(f"dodo webhook accepted type={event.type} id={event.id}")
    return JSONResponse({"received": True, "type": event.type})


@app.post("/api/match")
async def match(answers: Answers) -> Recommendation:
    return recommend(answers)


@app.post("/api/scan", response_model=None)
async def scan(body: ScanRequest, request: Request) -> Response:
    if await _rate_limited(request):
        return JSONResponse(
            {"error": "rate_limited"},
            status_code=429,
            headers={"retry-after": str(RETRY_AFTER_SECONDS)},
        )
    state = request.app.state
    transport = getattr(state, "transport", None)
    resolver = getattr(state, "resolver", None)
    if transport is None and resolver is None:
        try:  # inside a Worker there are no sockets: use fetch and DNS-over-HTTPS
            from worker_net import DohResolver, WorkerFetchTransport

            transport, resolver = WorkerFetchTransport(), DohResolver()
        except ImportError:
            pass  # CPython (dev and tests): the scanner's own defaults apply

    async def events() -> AsyncIterator[str]:
        async for event in scan_stream(
            body.url,
            transport=transport,
            resolver=resolver,
            allow_private=bool(getattr(state, "allow_private", False)),
        ):
            yield f"event: {event.kind}\ndata: {event.model_dump_json()}\n\n"
            result = event.result
            if event.kind == "done" and result is not None and not result.error and body.answers:
                report = build_report(body.answers, result)
                yield f"event: report\ndata: {report.model_dump_json()}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"cache-control": "no-store", "x-accel-buffering": "no"},
    )


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
    # FastAPI's default body echoes the offending input, which may be the person's URL.
    return JSONResponse({"error": "invalid_request"}, status_code=422)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception) -> JSONResponse:
    # Never echo the URL or the exception text: either could contain what the person typed.
    return JSONResponse({"error": "internal"}, status_code=500)


def parse_sse(text: str) -> list[tuple[str, Any]]:
    """Parse the stream (used by tests and the dev tooling)."""
    out: list[tuple[str, Any]] = []
    for block in text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        if "event" in lines:
            out.append((lines["event"], json.loads(lines["data"])))
    return out
