"""``connect``, ``test-purchase``, ``golive``, ``doctor``: thin front ends over ``merqli.connect``.

Keys never come from an argument: the environment or ``.env``, ``--key-stdin``, or a hidden prompt.
"""

from __future__ import annotations

import json
import sys
import webbrowser
from pathlib import Path
from typing import Annotated, Any

import click
import typer

from merqli.cli.i18n import t
from merqli.connect import (
    Line,
    Observed,
    Step,
    badge_svg,
    golive_plan,
    healthy,
    ops_factory,
    plan,
    run_connect,
    run_doctor,
    run_golive,
    run_test_purchase,
    tunnel,
)
from merqli.connect import keys as keymod
from merqli.connect.waiter import listener_waiter
from merqli.init import load_answers, load_state
from merqli.listen import Listener
from merqli.match.data import Provider, load_provider_data
from merqli.testing import SIGNING_PROVIDERS, SigningProvider

MARK = {"pass": "ok  ", "fail": "FAIL", "manual": "you ", "unknown": "?   ", "skipped": "    "}


def _provider(provider_id: str) -> Provider:
    try:
        provider = load_provider_data().get(provider_id)
    except KeyError:
        raise typer.BadParameter(f"unknown provider {provider_id!r}") from None
    if provider.connect is None:
        raise typer.BadParameter(t("connect.refuse.no_connect"))
    return provider


def _print(lines: list[Line]) -> None:
    for line in lines:
        typer.echo(f"  [{MARK[line.status]}] {t(line.message_key, **line.params)}")


def _show_step(step: Step) -> None:
    title = t(step.title_key)
    typer.echo(f"\n{title}")
    if step.instructions_key:
        typer.echo("  " + t(step.instructions_key, **step.params))
    if step.link:
        typer.echo(f"  {step.link}")


def _scheme(provider: Provider) -> SigningProvider:
    return provider.id if provider.id in SIGNING_PROVIDERS else "dodo"


def _read_key(root: Path, provider: Provider, mode: Any, use_stdin: bool) -> str | None:
    key, _source = keymod.acquire(root, provider.id, mode, use_stdin=use_stdin)
    return key


def register(app: typer.Typer) -> None:
    @app.command("connect", help=t("cli.connect.help"))
    def connect(
        provider_id: Annotated[str, typer.Argument(metavar="PROVIDER")],
        mode: Annotated[str, typer.Option(help="test (live is merqli golive).")] = "test",
        url: Annotated[str | None, typer.Option(help="Public https webhook address.")] = None,
        key_stdin: Annotated[bool, typer.Option(help="Read the key from standard input.")] = False,
        store: Annotated[str, typer.Option(help="env or keyring.")] = "env",
        listen_port: Annotated[int, typer.Option("--port", help="Local listener port.")] = 8787,
        listen: Annotated[
            bool, typer.Option(help="Your --url forwards to the local listener.")
        ] = False,
        update_url: Annotated[bool, typer.Option(help="Point the webhook at --url.")] = False,
        allow_unrestricted: Annotated[
            bool, typer.Option(help="Accept an unrestricted key.")
        ] = False,
        dry_run: Annotated[bool, typer.Option(help="Show the plan; call nothing.")] = False,
        yes: Annotated[
            bool, typer.Option("--yes", help="Assume you did each manual step.")
        ] = False,
        path: Annotated[Path, typer.Option(help="Project folder.")] = Path("."),
    ) -> None:
        root = path.resolve()
        provider = _provider(provider_id)
        if mode != "test":
            typer.echo(t("connect.refuse.live_key"), err=True)
            raise typer.Exit(2)
        if store not in ("env", "keyring"):
            raise typer.BadParameter("store must be env or keyring")
        answers = load_answers(root)
        factory = ops_factory(provider.id)
        state = load_state(root)
        steps = plan(provider, "test", answers, state, has_ops=factory is not None)
        typer.echo(t("connect.plan.header", provider=provider.name, mode="test"))
        for s in steps:
            who = t("connect.plan.automated" if s.kind == "automated" else "connect.plan.manual")
            typer.echo(
                f"  - {t(s.title_key)}: {who}, {t('connect.plan.minutes', minutes=s.est_minutes)}"
            )
        if dry_run:
            return

        key = _read_key(root, provider, "test", key_stdin) if factory else None
        listener: Listener | None = None
        proc = None
        webhook_url = url
        ask = sys.stdin.isatty() and not yes
        secret = keymod.env_name(provider.id, "test", "WEBHOOK_SECRET")
        try:
            if url is None and ask and tunnel.find_cloudflared():
                if typer.confirm(t("connect.tunnel.found", port=listen_port), default=True):
                    # The tunnel needs a listener on that port and a secret to verify with.
                    started = tunnel.start_tunnel(listen_port)
                    if started:
                        proc, webhook_url = started
                        typer.echo(t("connect.tunnel.warning"))
            elif url is None:
                typer.echo(
                    t("connect.tunnel.missing", command=tunnel.ONE_LINER.format(port=listen_port))
                )
            waiter = None
            if proc is not None or listen:
                from merqli.envfile import setting

                known = setting(secret, root / ".env")
                if known:
                    listener = Listener(
                        scheme=_scheme(provider),
                        secret=known,
                        port=listen_port,
                        emit=typer.echo,
                        testing_format=provider.id not in SIGNING_PROVIDERS,
                    )
                    listener.start()
                    waiter = listener_waiter(listener)
            result = run_connect(
                root,
                provider,
                answers=answers,
                state=state,
                url=webhook_url,
                key=key,
                factory=factory,
                secret_input=lambda: _secret_from(root, secret, key_stdin),
                confirm=(lambda s: True)
                if yes
                else (lambda s: typer.confirm(t("connect.step.confirm"), default=True)),
                say=_show_step,
                waiter=waiter,
                update_url=update_url,
                store=store,  # type: ignore[arg-type]
                allow_unrestricted=allow_unrestricted,
            )
        finally:
            if listener:
                listener.stop()
            if proc:
                proc.terminate()
        _print(result.lines)
        raise typer.Exit(0 if result.ok else 1)

    @app.command("test-purchase", help=t("cli.test_purchase.help"))
    def test_purchase(
        provider_id: Annotated[str, typer.Argument(metavar="PROVIDER")],
        open_browser: Annotated[bool, typer.Option("--open", help="Open the checkout.")] = False,
        key_stdin: Annotated[bool, typer.Option(help="Read the key from standard input.")] = False,
        listen_port: Annotated[int, typer.Option("--port", help="Local listener port.")] = 8787,
        wait: Annotated[float, typer.Option(help="Seconds to wait for the event.")] = 120.0,
        path: Annotated[Path, typer.Option(help="Project folder.")] = Path("."),
    ) -> None:
        root = path.resolve()
        provider = _provider(provider_id)
        factory = ops_factory(provider.id)
        key = _read_key(root, provider, "test", key_stdin) if factory else None
        from merqli.envfile import setting

        known = setting(keymod.env_name(provider.id, "test", "WEBHOOK_SECRET"), root / ".env")
        listener: Listener | None = None
        waiter = None
        if known:
            try:
                listener = Listener(
                    scheme=_scheme(provider),
                    secret=known,
                    port=listen_port,
                    emit=typer.echo,
                    testing_format=provider.id not in SIGNING_PROVIDERS,
                )
                listener.start()
                waiter = listener_waiter(listener)
            except OSError:
                listener = None  # the port is busy: your app may be using it
        try:
            result = run_test_purchase(
                root, provider, key=key, factory=factory, waiter=waiter, wait_seconds=wait
            )
        finally:
            if listener:
                listener.stop()
        if result.checkout_url:
            typer.echo(result.checkout_url)
            if open_browser:
                webbrowser.open(result.checkout_url)
        if result.cards:
            typer.echo(f"{t('cli.test_purchase.cards')}:")
            for number, note in result.cards:
                typer.echo(f"  {number}  {note}")
        else:
            typer.echo(t("cli.test_purchase.cards_check", link=result.docs or "-"))
        _print(result.lines)
        raise typer.Exit(0 if result.ok else 1)

    @app.command("golive", help=t("cli.golive.help"))
    def golive(
        provider_id: Annotated[str, typer.Argument(metavar="PROVIDER")],
        url: Annotated[str | None, typer.Option(help="Public https webhook address.")] = None,
        confirm_text: Annotated[
            str | None, typer.Option("--confirm", help="The provider name or GO LIVE.")
        ] = None,
        key_stdin: Annotated[
            bool, typer.Option(help="Read the live key from standard input.")
        ] = False,
        store: Annotated[str, typer.Option(help="env or keyring.")] = "env",
        allow_unrestricted: Annotated[
            bool, typer.Option(help="Accept an unrestricted key.")
        ] = False,
        checklist_done: Annotated[
            bool, typer.Option(help="You finished every checklist item.")
        ] = False,
        dry_run: Annotated[bool, typer.Option(help="Show the plan; call nothing.")] = False,
        path: Annotated[Path, typer.Option(help="Project folder.")] = Path("."),
    ) -> None:
        root = path.resolve()
        provider = _provider(provider_id)
        gp = golive_plan(provider, url)
        typer.echo(t("golive.header", provider=provider.name))
        for i, step in enumerate(gp.manual_steps, 1):
            typer.echo(f"  [ ] {i}. {step}")
        if not gp.verified:
            typer.echo(t("golive.check_docs") + (f" {gp.docs}" if gp.docs else ""))
        typer.echo(f"\n{t('golive.will_create')}:")
        for item in gp.creates:
            typer.echo(f"  - {item}")
        typer.echo(t("golive.remaining"))
        if dry_run:
            return
        interactive = sys.stdin.isatty()
        ticked = checklist_done or (
            interactive
            and all(
                typer.confirm(f"  {i}. {step}", default=False)
                for i, step in enumerate(gp.manual_steps, 1)
            )
        )
        typed = confirm_text
        if typed is None and interactive:
            typed = typer.prompt(t("golive.type_to_confirm", words=" / ".join(gp.confirm_words)))
        factory = ops_factory(provider.id)
        key = None
        if factory and ticked and typed and typed.strip() in gp.confirm_words:
            key, _ = keymod.acquire(root, provider.id, "live", use_stdin=key_stdin)
        result = run_golive(
            root,
            provider,
            url=url,
            typed=typed,
            ticked=ticked or (confirm_text is not None and not interactive and False),
            key=key,
            factory=factory,
            answers=load_answers(root),
            store=store,  # type: ignore[arg-type]
            allow_unrestricted=allow_unrestricted,
        )
        _print(result.lines)
        if result.ok and factory:
            _doctor(root, provider, "live", False, None)
        raise typer.Exit(0 if result.ok else 1)

    @app.command("doctor", help=t("cli.doctor.help"))
    def doctor(
        provider_id: Annotated[str | None, typer.Argument(metavar="[PROVIDER]")] = None,
        mode: Annotated[str, typer.Option(help="test or live.")] = "test",
        as_json: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
        badge: Annotated[Path | None, typer.Option(help="Write a small SVG badge here.")] = None,
        path: Annotated[Path, typer.Option(help="Project folder.")] = Path("."),
    ) -> None:
        root = path.resolve()
        if mode not in ("test", "live"):
            raise typer.BadParameter("mode must be test or live")
        if provider_id is None:
            known = list(load_state(root).get("objects", {}))
            if len(known) != 1:
                raise typer.BadParameter("name the provider, for example: merqli doctor dodo")
            provider_id = known[0]
        provider = _provider(provider_id)
        raise typer.Exit(_doctor(root, provider, mode, as_json, badge))


def _secret_from(root: Path, name: str, use_stdin: bool) -> str | None:
    from merqli.envfile import setting

    existing = setting(name, root / ".env")
    if existing:
        return existing
    if sys.stdin.isatty():
        import getpass

        return getpass.getpass(f"{name}: ").strip() or None
    return None


def _doctor(root: Path, provider: Provider, mode: Any, as_json: bool, badge: Path | None) -> int:
    factory = ops_factory(provider.id)
    checks = run_doctor(root, provider, mode=mode, factory=factory)
    if as_json:
        typer.echo(
            json.dumps(
                [{"id": c.id, "status": c.status, "params": c.params} for c in checks], indent=2
            )
        )
    else:
        typer.echo(t("doctor.header", provider=provider.name, mode=mode))
        for c in checks:
            typer.echo(f"  [{MARK.get(c.status, c.status):<4}] {t(c.title_key)}")
            if c.fix_key and c.status in ("fail", "warn"):
                typer.echo(f"         {t(c.fix_key)}")
        counts = {
            s: sum(1 for c in checks if c.status == s) for s in ("pass", "warn", "fail", "unknown")
        }
        typer.echo(t("doctor.summary", **counts))
    if badge is not None:
        badge.write_text(badge_svg(checks), "utf-8")
    return 0 if healthy(checks) else 1


__all__ = ["Observed", "click", "register"]
