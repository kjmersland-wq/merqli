"""``merqli init``: generate into a temp dir, lint it, import it and drive it with the framework's
own test client against the testing provider. Also: idempotence, golden files, detection."""

from __future__ import annotations

import importlib
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import pytest
from typer.testing import CliRunner

from merqli.cli import app
from merqli.core import offline
from merqli.entitlements import SqliteEntitlementStore
from merqli.init import InitOptions, apply_init, detect_frameworks, plan_init
from merqli.simulate import SCENARIOS, Reply, Sender
from merqli.testing import sign_webhook
from merqli.testing_events import build_payload

GOLDEN = Path(__file__).parent / "golden"
OPTIONS = InitOptions(project_id="proj_golden", seller_of_record="provider", billing="both")
FRAMEWORK_MARKERS = {
    "fastapi": "from fastapi import FastAPI\napp = FastAPI()\n",
    "flask": "from flask import Flask\napp = Flask(__name__)\n",
    "django": "",
}


def _scaffold(root: Path, framework: str) -> None:
    root.mkdir(parents=True, exist_ok=True)
    if framework == "django":
        (root / "manage.py").write_text("# django\n")
    else:
        (root / "app.py").write_text(FRAMEWORK_MARKERS[framework])


def _forget_billing() -> None:
    for name in [n for n in sys.modules if n == "billing" or n.startswith("billing.")]:
        del sys.modules[name]
    importlib.invalidate_caches()


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[[str], Path]]:
    monkeypatch.delenv("MERQLI_PROVIDER", raising=False)
    monkeypatch.delenv("MERQLI_WEBHOOK_SECRET", raising=False)

    def make(framework: str) -> Path:
        root = tmp_path / framework
        _scaffold(root, framework)
        apply_init(root, plan_init(root, InitOptions(project_id="proj_test")))
        monkeypatch.chdir(root)
        monkeypatch.syspath_prepend(str(root))
        _forget_billing()
        return root

    yield make
    _forget_billing()


def _sender(post: Callable[[str, bytes, dict[str, str]], tuple[int, Any]]) -> Sender:
    def send(url: str, body: bytes, headers: dict[str, str]) -> Reply:
        status, payload = post(urlparse(url).path, body, headers)
        effect = payload.get("effect") if isinstance(payload, dict) else None
        return Reply(status, effect if isinstance(effect, str) else None)

    return send


def _fastapi_post(root: Path) -> Callable[[str, bytes, dict[str, str]], tuple[int, Any]]:
    from billing.routes import router  # type: ignore[import-not-found]
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app_ = FastAPI()
    app_.include_router(router)
    client = TestClient(app_)

    def post(path: str, body: bytes, headers: dict[str, str]) -> tuple[int, Any]:
        r = client.post(path, content=body, headers=headers)
        return r.status_code, r.json()

    return post


def _flask_post(root: Path) -> Callable[[str, bytes, dict[str, str]], tuple[int, Any]]:
    from billing.routes import billing_bp  # type: ignore[import-not-found]
    from flask import Flask

    app_ = Flask(__name__)
    app_.register_blueprint(billing_bp)
    client = app_.test_client()

    def post(path: str, body: bytes, headers: dict[str, str]) -> tuple[int, Any]:
        r = client.post(path, data=body, headers=headers, content_type="application/json")
        return r.status_code, r.get_json()

    return post


def _django_post(root: Path) -> Callable[[str, bytes, dict[str, str]], tuple[int, Any]]:
    import django
    from django.conf import settings

    (root / "project_urls.py").write_text(
        "from django.urls import include, path\nurlpatterns = [path('', include('billing.urls'))]\n"
    )
    if not settings.configured:
        settings.configure(
            ROOT_URLCONF="project_urls", ALLOWED_HOSTS=["testserver"], SECRET_KEY="x", DEBUG=False
        )
        django.setup()
    sys.modules.pop("project_urls", None)
    from django.test import Client

    client = Client()

    def post(path: str, body: bytes, headers: dict[str, str]) -> tuple[int, Any]:
        r = client.post(path, data=body, content_type="application/json", headers=headers)
        return r.status_code, r.json()

    return post


POSTERS = {"fastapi": _fastapi_post, "flask": _flask_post, "django": _django_post}


@pytest.mark.parametrize("framework", ["fastapi", "flask", "django"])
def test_generated_code_is_lint_clean(project: Callable[[str], Path], framework: str) -> None:
    root = project(framework)
    ruff = shutil.which("ruff")
    assert ruff, "ruff must be installed to test generated code"
    result = subprocess.run(
        [ruff, "check", "--select", "E,F,I,UP,B", "--line-length", "100", "--no-cache", "billing"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("framework", ["fastapi", "flask", "django"])
def test_every_simulate_scenario_passes_against_the_generated_app(
    project: Callable[[str], Path], framework: str
) -> None:
    root = project(framework)
    send = _sender(POSTERS[framework](root))
    target = offline.resolve_target(root)
    assert target is not None
    results = offline.simulate(target, "all", send=send)
    assert set(results) == set(SCENARIOS)
    for name, checks in results.items():
        for check in checks:
            assert check.ok is True, f"{framework}/{name}: {check.label}: {check.detail}"


@pytest.mark.parametrize("framework", ["fastapi", "flask", "django"])
def test_grant_replay_bad_signature_and_refund(
    project: Callable[[str], Path], framework: str
) -> None:
    root = project(framework)
    post = POSTERS[framework](root)
    target = offline.resolve_target(root)
    assert target is not None
    store = SqliteEntitlementStore(root / "merqli_billing.db")

    def deliver(payload: dict[str, Any], secret: str | None = None) -> tuple[int, Any]:
        signed = sign_webhook(
            target.scheme,
            payload,
            secret or target.secret,
            timestamp=payload["created"],
            msg_id=payload["id"],
        )
        return post("/billing/webhook", signed.body, signed.headers)

    import time

    now = int(time.time())
    buy = build_payload("checkout.completed", "evt_1", now, id="chk_1", customer_id="cus_9")
    assert deliver(buy) == (200, {"ok": True, "effect": "granted"})
    assert store.has("cus_9")
    assert deliver(buy)[1]["effect"] == "duplicate"  # replay does not grant twice
    assert deliver(buy, secret="whsec_" + "QUFB" * 8)[0] == 400  # wrong secret
    refund = build_payload(
        "refund.created",
        "evt_2",
        now,
        id="ref_1",
        order_id="chk_1",
        amount={"amount": 100, "currency": "usd"},
    )
    assert deliver(refund)[1]["effect"] == "revoked"
    assert not store.has("cus_9")


def test_webhook_without_a_secret_does_not_verify(
    project: Callable[[str], Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = project("fastapi")
    (root / ".env").write_text("MERQLI_PROVIDER=testing\n")
    post = _fastapi_post(root)
    assert post("/billing/webhook", b"{}", {})[0] == 500


def test_rerunning_init_changes_nothing(tmp_path: Path) -> None:
    _scaffold(tmp_path, "fastapi")
    apply_init(tmp_path, plan_init(tmp_path, OPTIONS))

    def snapshot() -> dict[str, bytes]:
        return {
            str(p.relative_to(tmp_path)): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()
        }

    before = snapshot()
    plan = plan_init(tmp_path, OPTIONS)
    assert {f.action for f in plan.files} == {"unchanged"}
    assert plan.env_additions == []
    assert apply_init(tmp_path, plan) == []
    assert snapshot() == before


def test_user_edits_are_kept_unless_force(tmp_path: Path) -> None:
    _scaffold(tmp_path, "fastapi")
    apply_init(tmp_path, plan_init(tmp_path, OPTIONS))
    mine = tmp_path / "billing" / "settings.py"
    mine.write_text("# mine\n")
    plan = plan_init(tmp_path, OPTIONS)
    assert next(f for f in plan.files if f.path == "billing/settings.py").action == "keep"
    apply_init(tmp_path, plan)
    assert mine.read_text() == "# mine\n"
    forced = plan_init(tmp_path, InitOptions(project_id="proj_golden", force=True))
    assert next(f for f in forced.files if f.path == "billing/settings.py").action == "overwrite"


def test_env_is_gitignored_never_overwritten_and_private(tmp_path: Path) -> None:
    _scaffold(tmp_path, "fastapi")
    (tmp_path / ".gitignore").write_text("*.pyc")
    (tmp_path / ".env").write_text("MERQLI_PROVIDER=dodo\nOTHER=1\n")
    apply_init(tmp_path, plan_init(tmp_path, OPTIONS))
    env = (tmp_path / ".env").read_text()
    assert "MERQLI_PROVIDER=dodo" in env and "OTHER=1" in env and "MERQLI_WEBHOOK_SECRET=" in env
    assert oct((tmp_path / ".env").stat().st_mode & 0o777) == "0o600"
    ignore = (tmp_path / ".gitignore").read_text().splitlines()
    assert "*.pyc" in ignore and ".env" in ignore
    example = (tmp_path / ".env.example").read_text()
    assert "MERQLI_PROVIDER=testing" in example and "DODO_API_KEY=" in example
    assert "whsec_" not in example


def test_dry_run_writes_nothing_and_prints_the_plan(tmp_path: Path) -> None:
    _scaffold(tmp_path, "flask")
    result = CliRunner().invoke(app, ["init", "--dry-run", "--yes", "--path", str(tmp_path)])
    assert result.exit_code == 0
    assert "create    billing/routes.py" in result.output
    assert sorted(p.name for p in tmp_path.iterdir()) == ["app.py"]


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        ({}, []),
        ({"manage.py": ""}, ["django"]),
        ({"requirements.txt": "FastAPI==0.1\nuvicorn\n"}, ["fastapi"]),
        ({"pyproject.toml": 'dependencies = ["flask>=3"]'}, ["flask"]),
        ({"app.py": "import flask\nfrom fastapi import FastAPI"}, ["fastapi", "flask"]),
        ({"requirements.txt": "flask-cors\n"}, []),
        ({"manage.py": "", "requirements.txt": "flask\n"}, ["django", "flask"]),
    ],
)
def test_framework_detection(tmp_path: Path, files: dict[str, str], expected: list[str]) -> None:
    for name, text in files.items():
        (tmp_path / name).write_text(text)
    assert detect_frameworks(tmp_path) == expected


def test_no_framework_still_generates_the_core_with_a_note(tmp_path: Path) -> None:
    plan = plan_init(tmp_path, OPTIONS)
    assert plan.framework == "asgi" and plan.notes
    paths = {f.path for f in plan.files}
    assert "billing/webhook.py" in paths and "billing/routes.py" not in paths


def test_compliance_differs_for_mor_and_processor_and_keeps_the_disclaimer(tmp_path: Path) -> None:
    mor = plan_init(tmp_path, InitOptions(seller_of_record="provider"))
    own = plan_init(tmp_path, InitOptions(seller_of_record="merchant"))
    text = {p.path: p.content for p in mor.files}["COMPLIANCE.md"]
    other = {p.path: p.content for p in own.files}["COMPLIANCE.md"]
    assert text != other and "Merchant of Record" in text and "OSS" in other
    for body in (text, other):
        assert "This is information, not legal, tax, or accounting advice." in body


def test_mcp_plan_has_no_file_bodies_or_secrets(tmp_path: Path) -> None:
    from merqli.mcp.tools import merqli_init_plan

    _scaffold(tmp_path, "fastapi")
    data = merqli_init_plan(str(tmp_path))
    assert data["framework"] == "fastapi"
    assert all(set(f) == {"path", "action"} for f in data["files"])
    assert "whsec_" not in json.dumps(data)


def test_golden_fastapi_files(tmp_path: Path) -> None:
    _scaffold(tmp_path, "fastapi")
    current = {f.path: f.content for f in plan_init(tmp_path, OPTIONS).files}
    path = GOLDEN / "init_fastapi.json"
    if os.environ.get("MERQLI_UPDATE_GOLDEN") == "1":
        path.write_text(json.dumps(current, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
    assert json.loads(path.read_text()) == current
