"""The Match & Ready API under CPython (the Pyodide run needs Cloudflare tooling)."""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests import site_fixtures as sf

SRC = Path(__file__).resolve().parents[2] / "worker" / "api" / "src" / "app.py"
ORIGIN = "https://merqli.kjmersland.workers.dev"


class Env:
    def __init__(self, **values: Any) -> None:
        self.__dict__.update(values)


class Limiter:
    def __init__(self, allow: int) -> None:
        self.left = allow
        self.keys: list[str] = []

    async def limit(self, options: dict[str, str]) -> Any:
        self.keys.append(options["key"])
        self.left -= 1
        return Env(success=self.left >= 0)


@pytest.fixture
def api() -> Iterator[Any]:
    spec = importlib.util.spec_from_file_location("worker_api_app", SRC)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["worker_api_app"] = module
    spec.loader.exec_module(module)
    module.app.state.env = Env(
        ALLOWED_ORIGINS=ORIGIN + ",https://merqli.com", ENVIRONMENT="development"
    )
    module.app.state.transport = sf.transport_for({"acme.test": sf.NO_REFUND})
    module.app.state.resolver = sf.FakeResolver()
    yield module
    sys.modules.pop("worker_api_app", None)


def test_match_returns_the_same_recommendation_as_the_sdk(api: Any) -> None:
    client = TestClient(api.app)
    r = client.post(
        "/api/match",
        json={"country": "PL", "entity": "individual", "sells": ["saas"]},
        headers={"origin": ORIGIN},
    )
    assert r.status_code == 200
    assert r.json()["best"] == "dodo"
    assert r.headers["access-control-allow-origin"] == ORIGIN


def test_match_accepts_tax_handling_and_the_legacy_wants_mor(api: Any) -> None:
    client = TestClient(api.app)
    base = {"country": "NO", "entity": "sole_trader", "sells": ["saas"]}
    unsure = client.post("/api/match", json=base, headers={"origin": ORIGIN}).json()
    assert unsure["answers"]["tax_handling"] == "unsure" and unsure["tax_advice"] is not None
    legacy = client.post(
        "/api/match", json={**base, "wants_mor": False}, headers={"origin": ORIGIN}
    ).json()
    assert legacy["answers"]["tax_handling"] == "self" and legacy["tax_advice"] is None
    assert all(m["role"] == "processor" for m in legacy["main"])


def test_scan_streams_checks_then_done(api: Any) -> None:
    client = TestClient(api.app)
    r = client.post("/api/scan", json={"url": "https://acme.test/"}, headers={"origin": ORIGIN})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    events = api.parse_sse(r.text)
    kinds = [k for k, _ in events]
    assert kinds[-1] == "done" and kinds.count("check") == 18
    done = events[-1][1]["result"]
    assert done["error"] is None and len(done["checks"]) == 18


def test_scan_with_answers_ends_with_a_report(api: Any) -> None:
    client = TestClient(api.app)
    body = {
        "url": "https://acme.test/",
        "answers": {"country": "PL", "entity": "individual", "sells": ["saas"]},
    }
    events = api.parse_sse(client.post("/api/scan", json=body).text)
    assert [k for k, _ in events][-2:] == ["done", "report"]
    report = events[-1][1]
    assert report["recommendation"]["best"] == "dodo"
    assert report["fixes"][0]["check_id"] == "refund_cancellation"
    assert {r["provider_id"] for r in report["readiness"]} >= {"dodo", "paddle"}


def test_scan_refuses_private_targets(api: Any) -> None:
    client = TestClient(api.app)
    for url in ("http://127.0.0.1/", "http://169.254.169.254/", "https://acme.test:8443/"):
        r = client.post("/api/scan", json={"url": url})
        done = api.parse_sse(r.text)[-1][1]["result"]
        assert done["error"], url


def test_disallowed_origin_is_refused_and_preflight_is_answered(api: Any) -> None:
    client = TestClient(api.app)
    bad = client.post("/api/match", json={}, headers={"origin": "https://evil.example"})
    assert bad.status_code == 403
    assert "access-control-allow-origin" not in bad.headers
    pre = client.options("/api/scan", headers={"origin": "https://merqli.com"})
    assert pre.status_code == 204
    assert pre.headers["access-control-allow-origin"] == "https://merqli.com"


def test_rate_limit_is_per_ip_and_returns_429(api: Any) -> None:
    limiter = Limiter(allow=2)
    api.app.state.env = Env(ALLOWED_ORIGINS=ORIGIN, ENVIRONMENT="production", SCAN_LIMITER=limiter)
    client = TestClient(api.app)
    codes = [
        client.post(
            "/api/scan",
            json={"url": "https://acme.test/"},
            headers={"cf-connecting-ip": "203.0.113.7"},
        ).status_code
        for _ in range(3)
    ]
    assert codes == [200, 200, 429]
    assert set(limiter.keys) == {"203.0.113.7"}


def test_production_without_a_limiter_fails_closed(api: Any) -> None:
    api.app.state.env = Env(ALLOWED_ORIGINS=ORIGIN, ENVIRONMENT="production")
    r = TestClient(api.app).post("/api/scan", json={"url": "https://acme.test/"})
    assert r.status_code == 429


def test_invalid_body_is_rejected_without_echoing_input(api: Any) -> None:
    r = TestClient(api.app).post("/api/scan", json={"url": ""})
    assert r.status_code == 422
    secret = "https://" + "x" * 3000
    r = TestClient(api.app).post("/api/scan", json={"url": secret})
    assert r.status_code == 422 and "xxx" not in r.text


def test_production_with_a_failing_limiter_fails_closed(api: Any) -> None:
    class Broken:
        def limit(self, _arg: object) -> object:
            raise RuntimeError("binding not callable")

    api.app.state.env = Env(ALLOWED_ORIGINS=ORIGIN, ENVIRONMENT="production", SCAN_LIMITER=Broken())
    r = TestClient(api.app).post("/api/scan", json={"url": "https://acme.test/"})
    assert r.status_code == 429


def test_health_answers_on_both_paths(api: Any) -> None:
    client = TestClient(api.app)
    assert client.get("/health").status_code == 200
    assert client.get("/api/health").status_code == 200


def _polar_client(api: Any, secret: str | None) -> TestClient:
    values: dict[str, Any] = {"ALLOWED_ORIGINS": ORIGIN, "ENVIRONMENT": "development"}
    if secret:
        values["POLAR_WEBHOOK_SECRET"] = secret
    api.app.state.env = Env(**values)
    return TestClient(api.app)


def test_polar_webhook_accepts_a_signed_event(api: Any) -> None:
    from merqli.testing import generate_webhook_secret, sign_webhook

    secret = generate_webhook_secret("polar", seed=1)
    signed = sign_webhook("polar", {"type": "payment.succeeded", "data": {}}, secret)
    res = _polar_client(api, secret).post(
        "/webhooks/polar", content=signed.body, headers=signed.headers
    )
    assert res.status_code == 200 and res.json()["received"] is True


def test_polar_webhook_rejects_a_bad_signature(api: Any) -> None:
    from merqli.testing import generate_webhook_secret, sign_webhook

    signed = sign_webhook(
        "polar", {"type": "payment.succeeded"}, generate_webhook_secret("polar", seed=1)
    )
    other = generate_webhook_secret("polar", seed=2)
    res = _polar_client(api, other).post(
        "/webhooks/polar", content=signed.body, headers=signed.headers
    )
    assert res.status_code == 400 and res.json() == {"error": "invalid_webhook"}


def test_polar_webhook_without_a_secret_is_503(api: Any) -> None:
    res = _polar_client(api, None).post("/webhooks/polar", content=b"{}")
    assert res.status_code == 503
