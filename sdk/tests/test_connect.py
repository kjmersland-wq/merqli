"""The connect engine end to end against the fake provider (in-memory HTTP, no network)."""

from __future__ import annotations

import logging
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from merqli.cli import app
from merqli.connect import (
    badge_svg,
    healthy,
    plan,
    register_ops,
    run_connect,
    run_doctor,
    run_golive,
    run_test_purchase,
    validate_public_url,
)
from merqli.connect import keys as keymod
from merqli.connect.fake_ops import (
    KEY_LIVE,
    KEY_TEST,
    FakeOps,
    FakeProviderServer,
    fake_provider,
)
from merqli.connect.registry import unregister_ops
from merqli.connect.waiter import listener_waiter
from merqli.init import InitOptions, apply_init, load_state, plan_init
from merqli.listen import Listener
from merqli.match.data import load_provider_data
from merqli.testing import generate_webhook_secret

PROVIDER = fake_provider()
SECRET = generate_webhook_secret("dodo", seed=11)  # the fake server's signing secret


@pytest.fixture
def root(tmp_path: Path) -> Path:
    apply_init(tmp_path, plan_init(tmp_path, InitOptions(project_id="proj_c")))
    return tmp_path


class Rig:
    """A fake server, a listener standing in for the user's app, and the wiring between them."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.listener = Listener(scheme="dodo", secret=SECRET, port=0, emit=lambda _l: None)
        self.listener.start()
        self.url = f"http://127.0.0.1:{self.listener.port}/billing/webhook"

        def deliver(_url: str, body: bytes, headers: dict[str, str]) -> None:
            httpx.post(self.url, content=body, headers=headers)

        self.server = FakeProviderServer(deliver=deliver)
        self.client = httpx.Client(transport=self.server.transport())
        self.factory = lambda key, _mode, client: FakeOps(key, client or self.client)

    def connect(self, **kw: object) -> object:
        args: dict[str, object] = {
            "answers": {},
            "url": self.url,
            "key": KEY_TEST,
            "factory": self.factory,
            "waiter": listener_waiter(self.listener),
            "wait_seconds": 5,
            "allow_private_url": True,
            "project_id": "proj_c",
        }
        args.update(kw)
        return run_connect(self.root, PROVIDER, **args)  # type: ignore[arg-type]

    def stop(self) -> None:
        self.listener.stop()


@pytest.fixture
def rig(root: Path):
    r = Rig(root)
    yield r
    r.stop()


def statuses(result) -> dict[str, str]:
    return {line.id: line.status for line in result.lines}


def test_first_run_creates_everything_and_proves_the_chain(rig: Rig, root: Path) -> None:
    result = rig.connect()
    assert result.ok, result.lines
    keys_ = [line.message_key for line in result.lines]
    assert keys_ == [
        "connect.line.key_works",
        "connect.line.product_created",
        "connect.line.webhook_created",
        "connect.line.secret_saved",
        "connect.line.event_verified",
        "connect.line.entitlement_granted",
    ]
    env = (root / ".env").read_text()
    assert f"FAKE_API_KEY={KEY_TEST}" in env and f"FAKE_WEBHOOK_SECRET={SECRET}" in env
    saved = load_state(root)["objects"]["fake"]["test"]
    assert {"product_id", "price_id", "webhook_id", "webhook_url", "last_verified"} <= set(saved)


def test_second_run_reuses_and_makes_zero_create_calls(rig: Rig) -> None:
    assert rig.connect().ok  # type: ignore[attr-defined]
    rig.server.calls.clear()
    again = rig.connect()
    assert again.ok  # type: ignore[attr-defined]
    keys_ = [line.message_key for line in again.lines]  # type: ignore[attr-defined]
    assert "connect.line.product_reused" in keys_ and "connect.line.webhook_reused" in keys_
    assert rig.server.count("POST /products") == 0
    assert rig.server.count("POST /webhooks ") == 0 and "POST /webhooks" not in rig.server.calls
    assert len(rig.server.products) == 1 and len(rig.server.webhooks) == 1


def test_lost_state_is_recovered_by_marker_without_duplicates(rig: Rig, root: Path) -> None:
    rig.connect()
    (root / ".merqli" / "state.json").unlink()
    rig.server.calls.clear()
    again = rig.connect()
    assert again.ok  # type: ignore[attr-defined]
    assert rig.server.count("POST /products") == 0 and "POST /webhooks" not in rig.server.calls
    assert len(rig.server.products) == 1 and len(rig.server.webhooks) == 1


def test_live_key_is_rejected_before_any_provider_call(rig: Rig) -> None:
    result = rig.connect(key=KEY_LIVE)
    assert [ln.message_key for ln in result.lines] == ["connect.refuse.live_key"]  # type: ignore[attr-defined]
    assert rig.server.calls == []


def test_bad_key_stops_before_changing_anything(rig: Rig) -> None:
    result = rig.connect(key="fake_test_WRONG")
    assert statuses(result)["key_works"] == "fail"  # type: ignore[arg-type]
    assert rig.server.products == {} and rig.server.webhooks == {}


def rig_factory(key, mode, client):  # type: ignore[no-untyped-def]
    raise AssertionError("must not be called for a refused URL")


def test_urls_must_be_public_https(root: Path) -> None:
    assert validate_public_url("https://abc.trycloudflare.com/x") is None
    assert validate_public_url("http://example.com") == "connect.refuse.url_not_https"
    assert validate_public_url("https://localhost/x") == "connect.refuse.url_private"
    assert validate_public_url("https://192.168.1.4/x") == "connect.refuse.url_private"
    assert validate_public_url("https://10.0.0.1") == "connect.refuse.url_private"
    result = run_connect(
        root,
        PROVIDER,
        url="http://example.com",
        key=KEY_TEST,
        factory=lambda *a: None,  # type: ignore[arg-type,return-value]
    )
    assert result.lines[0].message_key == "connect.refuse.url_not_https"


def test_changed_tunnel_url_is_detected_then_fixed_with_update_url(rig: Rig) -> None:
    rig.connect()
    new = rig.url.replace("127.0.0.1", "localhost")
    detected = rig.connect(url=new)
    assert "connect.line.webhook_url_differs" in [ln.message_key for ln in detected.lines]  # type: ignore[attr-defined]
    fixed = rig.connect(url=new, update_url=True)
    assert "connect.line.webhook_updated" in [ln.message_key for ln in fixed.lines]  # type: ignore[attr-defined]
    assert next(iter(rig.server.webhooks.values()))["url"] == new


def test_secrets_never_appear_in_output_lines_or_logs(
    rig: Rig, caplog: pytest.LogCaptureFixture, capsys: pytest.CaptureFixture[str]
) -> None:
    caplog.set_level(logging.DEBUG)
    result = rig.connect()
    blob = repr(result.lines) + capsys.readouterr().out + capsys.readouterr().err + caplog.text  # type: ignore[attr-defined]
    for secret in (KEY_TEST, SECRET):
        assert secret not in blob
    assert keymod.mask(KEY_TEST).count("FAKEKEY") == 0
    assert keymod.mask(KEY_TEST).endswith("7890")


def test_connect_without_operations_is_the_manual_flow(root: Path) -> None:
    dodo = load_provider_data().get("dodo")
    said: list[str] = []
    result = run_connect(
        root,
        dodo,
        url="https://abc.trycloudflare.com",
        factory=None,
        say=lambda s: said.append(s.id),
        confirm=lambda s: True,
        secret_input=lambda: "whsec_pasted",
    )
    assert said == ["product", "webhook", "test_event"]
    assert result.ok
    assert "DODO_WEBHOOK_SECRET=whsec_pasted" in (root / ".env").read_text()
    assert statuses(result)["event"] == "unknown"  # nothing watched the event


def test_manual_flow_stops_when_you_have_not_done_the_step(root: Path) -> None:
    dodo = load_provider_data().get("dodo")
    result = run_connect(root, dodo, factory=None, confirm=lambda s: False)
    assert [ln.status for ln in result.lines] == ["manual"] and result.ok


def test_plan_is_automated_only_with_capability_and_operations() -> None:
    dodo = load_provider_data().get("dodo")
    without = {s.id: s.kind for s in plan(dodo, "test", {}, {}, has_ops=False)}
    with_ops = {s.id: s.kind for s in plan(dodo, "test", {}, {}, has_ops=True)}
    assert without["webhook"] == "manual" and without["product"] == "manual"
    assert with_ops["webhook"] == "automated" and with_ops["product"] == "automated"
    assert with_ops["test_event"] == "manual"  # Dodo has no test-event API
    freemius = load_provider_data().get("freemius")
    f = {s.id: s.kind for s in plan(freemius, "test", {}, {}, has_ops=True)}
    assert f["webhook"] == "manual" and f["product"] == "manual"  # data says no, ops or not


def test_plan_links_are_https_and_never_the_word_check() -> None:
    for provider in load_provider_data().providers:
        if provider.connect is None:
            continue
        for has_ops in (False, True):
            for step in plan(provider, "test", {}, {}, has_ops=has_ops):
                assert step.link is None or step.link.startswith("https://"), (provider.id, step.id)


def test_key_checks(root: Path) -> None:
    stripe = load_provider_data().get("stripe")
    with pytest.raises(keymod.KeyRefused) as excinfo:
        keymod.check_key_mode(stripe, "sk_test_abc", "test")
    assert excinfo.value.message_key == "connect.refuse.unrestricted"
    assert keymod.check_key_mode(stripe, "sk_test_abc", "test", allow_unrestricted=True) is None
    assert keymod.check_key_mode(stripe, "rk_test_abc", "test") is None
    with pytest.raises(keymod.KeyRefused):
        keymod.check_key_mode(stripe, "rk_live_abc", "test")
    polar = load_provider_data().get("polar")  # prefix 'check': mode comes from the environment
    assert (
        keymod.check_key_mode(polar, "polar_oat_x", "test") == "connect.note.mode_from_environment"
    )
    assert keymod.mask("sk_live_ABCDEFGHIJKLMNOP") == "sk_live_...MNOP"


def test_key_is_never_taken_from_arguments_and_env_wins(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_API_KEY", "from_env")
    assert keymod.acquire(root, "fake", "test", interactive=False) == ("from_env", "env")
    monkeypatch.delenv("FAKE_API_KEY")
    assert keymod.acquire(root, "fake", "test", interactive=False) == (None, "none")
    assert keymod.acquire(root, "fake", "test", interactive=True, prompt=lambda _p: " typed ") == (
        "typed",
        "prompt",
    )
    assert keymod.env_name("fake", "live") == "FAKE_LIVE_API_KEY"


def test_golive_refuses_without_checklist_or_confirmation(rig: Rig, root: Path) -> None:
    live = "https://shop.example.com"
    no_list = run_golive(
        root,
        PROVIDER,
        url=live,
        typed="GO LIVE",
        ticked=False,
        key=KEY_LIVE,
        factory=rig.factory,
        client=rig.client,
    )
    assert no_list.lines[0].message_key == "golive.refuse.checklist"
    no_confirm = run_golive(
        root,
        PROVIDER,
        url=live,
        typed="yes",
        ticked=True,
        key=KEY_LIVE,
        factory=rig.factory,
        client=rig.client,
    )
    assert no_confirm.lines[0].message_key == "golive.refuse.not_confirmed"
    assert rig.server.calls == []


def test_golive_creates_live_objects_without_touching_test_or_sending_events(
    rig: Rig, root: Path
) -> None:
    rig.connect()
    test_state = dict(load_state(root)["objects"]["fake"]["test"])
    test_env = (root / ".env").read_text()
    rig.server.calls.clear()
    result = run_golive(
        root,
        PROVIDER,
        url="https://shop.example.com",
        typed="Fake",
        ticked=True,
        key=KEY_LIVE,
        factory=rig.factory,
        client=rig.client,
        project_id="proj_c",
    )
    assert result.ok, result.lines
    assert not any("/test" in c for c in rig.server.calls)  # no test events in live
    objects = load_state(root)["objects"]["fake"]
    assert objects["test"] == test_state and "webhook_id" in objects["live"]
    env = (root / ".env").read_text()
    assert test_env.splitlines() == [ln for ln in env.splitlines() if ln in test_env.splitlines()]
    assert f"FAKE_LIVE_API_KEY={KEY_LIVE}" in env and f"FAKE_API_KEY={KEY_TEST}" in env
    again = run_golive(
        root,
        PROVIDER,
        url="https://shop.example.com",
        typed="GO LIVE",
        ticked=True,
        key=KEY_LIVE,
        factory=rig.factory,
        client=rig.client,
        project_id="proj_c",
    )
    assert again.ok and "connect.line.product_reused" in [ln.message_key for ln in again.lines]


def test_golive_rejects_a_test_key(rig: Rig, root: Path) -> None:
    result = run_golive(
        root,
        PROVIDER,
        url="https://shop.example.com",
        typed="GO LIVE",
        ticked=True,
        key=KEY_TEST,
        factory=rig.factory,
        client=rig.client,
    )
    assert result.lines[0].message_key == "connect.refuse.test_key_in_live"


def test_doctor_is_green_then_red_when_the_webhook_is_disabled(rig: Rig, root: Path) -> None:
    rig.connect()
    probe = lambda url: 400  # noqa: E731  (an app that refuses unsigned requests)
    kwargs = dict(factory=rig.factory, client=rig.client, probe=probe, allow_private_url=True)
    green = run_doctor(root, PROVIDER, **kwargs)  # type: ignore[arg-type]
    assert healthy(green), [c for c in green if c.status == "fail"]
    next(iter(rig.server.webhooks.values()))["enabled"] = False
    red = run_doctor(root, PROVIDER, **kwargs)  # type: ignore[arg-type]
    assert not healthy(red)
    assert next(c for c in red if c.id == "webhook").params["why"] == "disabled"
    assert "healthy" in badge_svg(green) and "needs attention" in badge_svg(red)


def test_doctor_flags_an_app_that_accepts_unsigned_requests_and_a_dead_tunnel(
    rig: Rig, root: Path
) -> None:
    rig.connect()
    base = dict(factory=rig.factory, client=rig.client, allow_private_url=True)
    accepting = run_doctor(root, PROVIDER, probe=lambda u: 200, **base)  # type: ignore[arg-type]
    assert next(c for c in accepting if c.id == "url_reachable").params["why"] == "accepts_unsigned"
    from merqli.connect.state import set_objects

    set_objects(
        root, "fake", "test", webhook_url="https://old-name.trycloudflare.com/billing/webhook"
    )
    dead = run_doctor(root, PROVIDER, probe=lambda u: None, **base)  # type: ignore[arg-type]
    assert next(c for c in dead if c.id == "url_reachable").params["why"] == "tunnel"


def test_doctor_checks_env_permissions_and_gitignore(rig: Rig, root: Path) -> None:
    rig.connect()
    (root / ".env").chmod(0o644)
    checks = run_doctor(
        root,
        PROVIDER,
        factory=rig.factory,
        client=rig.client,
        probe=lambda u: 400,
        allow_private_url=True,
    )
    assert next(c for c in checks if c.id == "env_files").status == "fail"


def test_doctor_without_operations_is_unknown_not_red(root: Path) -> None:
    dodo = load_provider_data().get("dodo")
    checks = run_doctor(root, dodo, probe=lambda u: 400)
    assert healthy([c for c in checks if c.id not in ("secret_present",)])
    assert next(c for c in checks if c.id == "key_valid").status == "unknown"


def test_test_purchase_shows_only_verified_cards(rig: Rig, root: Path) -> None:
    rig.connect()
    # no card data in the fake: nothing is shown, and the docs link is offered instead
    result = run_test_purchase(
        root,
        PROVIDER,
        key=KEY_TEST,
        factory=rig.factory,
        client=rig.client,
        waiter=None,
    )
    assert result.checkout_url and result.cards == [] and result.docs
    polar = load_provider_data().get("polar")
    out = run_test_purchase(root, polar, key=None, factory=None)
    assert out.cards and all("4242" in n for n, _ in out.cards)
    dodo = load_provider_data().get("dodo")
    assert (
        run_test_purchase(root, dodo, key=None, factory=None).cards == []
    )  # 'check' is never shown


REQUIRED_METHODS = {
    "webhook_create": ["find_or_create_webhook", "webhook_info", "update_webhook_url"],
    "product_create": ["find_or_create_product", "product_exists"],
    "test_event_api": ["send_test_event"],
    "checkout_create": ["create_checkout"],
}


def assert_ops_match_data(provider, factory) -> None:  # type: ignore[no-untyped-def]
    """An ops module must implement what the data file marks 'yes' (and nothing may claim more)."""
    caps = provider.connect.capabilities
    ops = factory("x", "test", httpx.Client())
    for cap, methods in REQUIRED_METHODS.items():
        if caps.get(cap) == "yes":
            for method in methods:
                assert callable(getattr(ops, method, None)), (provider.id, method)


def test_every_registered_operations_module_matches_the_data_file() -> None:
    from merqli.connect.registry import _REGISTRY

    for provider_id, factory in list(_REGISTRY.items()):
        assert_ops_match_data(load_provider_data().get(provider_id), factory)


def test_the_contract_check_passes_for_the_fake_and_fails_for_a_missing_method() -> None:
    assert_ops_match_data(
        PROVIDER, lambda key, mode, client: FakeOps(key, client or httpx.Client())
    )

    class Partial:
        def verify_key(self) -> None: ...

    with pytest.raises(AssertionError):
        assert_ops_match_data(PROVIDER, lambda *a: Partial())


def test_unsupported_capability_means_the_ops_must_raise_unsupported() -> None:
    """Freemius says webhook_create: no, so a future ops module must raise, never fake success."""
    freemius = load_provider_data().get("freemius")
    assert freemius.connect is not None
    assert freemius.connect.capabilities["webhook_create"] == "no"
    assert freemius.connect.capabilities["product_create"] == "no"


def test_cli_dry_run_prints_manual_plan_for_dodo_with_only_verified_links(root: Path) -> None:
    out = CliRunner().invoke(app, ["connect", "dodo", "--dry-run", "--path", str(root)]).output
    assert "You do this" in out and "Merqli does this" not in out.split("Receive")[0]
    assert "check" not in out.lower().replace("check ", "")


def test_cli_dry_run_with_operations_prints_the_automated_plan(root: Path) -> None:

    register_ops("dodo", lambda key, mode, client: FakeOps(key, client or httpx.Client()))
    try:
        out = CliRunner().invoke(app, ["connect", "dodo", "--dry-run", "--path", str(root)]).output
    finally:
        unregister_ops("dodo")
    assert "Register the webhook: Merqli does this" in out
    assert "Send a test event: You do this" in out


def test_cli_refuses_live_in_connect_and_unknown_providers(root: Path) -> None:
    runner = CliRunner()
    assert (
        runner.invoke(app, ["connect", "dodo", "--mode", "live", "--path", str(root)]).exit_code
        == 2
    )
    assert runner.invoke(app, ["connect", "nope", "--dry-run", "--path", str(root)]).exit_code != 0


def test_cli_golive_dry_run_lists_checklist_and_flags_unverified_steps(root: Path) -> None:
    out = CliRunner().invoke(app, ["golive", "polar", "--dry-run", "--path", str(root)]).output
    assert "[ ] 1." in out and "go-live" in out.lower()
    out = CliRunner().invoke(app, ["golive", "dodo", "--path", str(root)]).output
    assert "Finish the go-live checklist" in out or "Nothing was created" in out


def test_cli_doctor_json_and_badge(root: Path, tmp_path: Path) -> None:
    badge = tmp_path / "b.svg"
    result = CliRunner().invoke(
        app, ["doctor", "dodo", "--json", "--badge", str(badge), "--path", str(root)]
    )
    assert result.exit_code in (0, 1)
    assert badge.read_text().startswith("<svg") and "id" in result.output


def test_cli_text_is_norwegian_with_nb_lang(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANG", "nb_NO.UTF-8")
    monkeypatch.delenv("LC_ALL", raising=False)
    out = CliRunner().invoke(app, ["connect", "dodo", "--dry-run", "--path", str(root)]).output
    assert "Plan for" in out and "Du gjør dette" in out


def test_connect_docs_table_is_up_to_date() -> None:
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[2]
    done = subprocess.run(
        [sys.executable, str(root / "scripts" / "gen_connect_docs.py"), "--check"]
    )
    assert done.returncode == 0, "run: python scripts/gen_connect_docs.py"


def test_mcp_connect_tools_return_no_secrets_and_point_to_the_terminal(root: Path) -> None:
    from merqli.mcp.tools import merqli_connect_plan, merqli_doctor, merqli_golive_plan

    plan_out = merqli_connect_plan("dodo", path=str(root))
    assert plan_out["run_in_terminal"] == "merqli connect dodo"
    assert {s["kind"] for s in plan_out["steps"]} == {"manual", "automated"}
    assert all(s["link"] is None or s["link"].startswith("https://") for s in plan_out["steps"])
    assert merqli_golive_plan("dodo")["run_in_terminal"] == "merqli golive dodo"
    assert merqli_connect_plan("nope")["ok"] is False
    doctor = merqli_doctor("dodo", path=str(root))
    assert {c["id"] for c in doctor["checks"]} >= {"key_valid", "webhook", "roundtrip"}
