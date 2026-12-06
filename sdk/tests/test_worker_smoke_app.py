"""The smoke Worker's FastAPI app under CPython (the Pyodide run needs Cloudflare tooling)."""

import importlib.util
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from merqli.testing import sign_webhook

SRC = Path(__file__).resolve().parents[2] / "worker" / "smoke" / "src" / "app.py"

ENV = {
    "STRIPE_WEBHOOK_SECRET": "whsec_t_stripe",
    "STANDARD_WEBHOOK_SECRET": "whsec_dGVzdC1zdGFuZGFyZC1zZWNyZXQ=",
    "PADDLE_WEBHOOK_SECRET": "pdl_t_paddle",
    "FREEMIUS_SECRET": "sk_t_freemius",
    "SELFTEST": "1",
}


class Env:
    def __init__(self, **values: str) -> None:
        self.__dict__.update(values)


@pytest.fixture
def client() -> TestClient:
    spec = importlib.util.spec_from_file_location("worker_smoke_app", SRC)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["worker_smoke_app"] = module
    spec.loader.exec_module(module)
    module.app.state.env = Env(**ENV)
    return TestClient(module.app)


PAYLOAD = {"id": "evt_1", "event_id": "evt_1", "type": "x"}
CASES = [
    ("stripe", "stripe", "STRIPE_WEBHOOK_SECRET", "stripe"),
    ("standard", "dodo", "STANDARD_WEBHOOK_SECRET", "dodo"),
    ("paddle", "paddle", "PADDLE_WEBHOOK_SECRET", "paddle"),
    ("freemius", "freemius", "FREEMIUS_SECRET", "freemius"),
]


def test_health(client: TestClient) -> None:
    assert client.get("/health").json()["ok"] is True


@pytest.mark.parametrize(("scheme", "signer", "secret_name", "provider"), CASES)
def test_signed_events_verify(
    client: TestClient, scheme: str, signer: str, secret_name: str, provider: str
) -> None:
    signed = sign_webhook(signer, PAYLOAD, ENV[secret_name])  # type: ignore[arg-type]
    r = client.post(f"/webhooks/{scheme}", content=signed.body, headers=signed.headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["provider"] == provider and body["type"] == "unknown"
    assert body["idempotency_key"].startswith(f"{provider}:")


@pytest.mark.parametrize(("scheme", "signer", "secret_name", "provider"), CASES)
def test_tampered_body_is_401(
    client: TestClient, scheme: str, signer: str, secret_name: str, provider: str
) -> None:
    signed = sign_webhook(signer, PAYLOAD, ENV[secret_name])  # type: ignore[arg-type]
    r = client.post(f"/webhooks/{scheme}", content=signed.body + b" ", headers=signed.headers)
    assert r.status_code == 401
    assert ENV[secret_name] not in r.text


def test_expired_is_401_and_unknown_scheme_404(client: TestClient) -> None:
    signed = sign_webhook("stripe", PAYLOAD, ENV["STRIPE_WEBHOOK_SECRET"], timestamp=1_000_000_000)
    r = client.post("/webhooks/stripe", content=signed.body, headers=signed.headers)
    assert r.status_code == 401
    assert client.post("/webhooks/nope", content=b"{}").status_code == 404


def test_polar_via_standard_scheme(client: TestClient) -> None:
    signed = sign_webhook("polar", PAYLOAD, ENV["STANDARD_WEBHOOK_SECRET"])
    r = client.post(
        "/webhooks/standard?provider=polar", content=signed.body, headers=signed.headers
    )
    assert r.json()["provider"] == "polar"


def test_selftest_and_missing_secret(client: TestClient) -> None:
    out = client.get("/selftest").json()
    assert set(out) >= {"stripe", "standard", "paddle", "freemius"}
    client.app.state.env = Env(SELFTEST="0")  # type: ignore[attr-defined]
    assert client.get("/selftest").status_code == 404
    client.app.state.env = Env()  # type: ignore[attr-defined]
    assert client.post("/webhooks/stripe", content=b"{}").status_code == 500
