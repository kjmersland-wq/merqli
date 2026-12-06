"""Merqli command line interface. Commands are added milestone by milestone."""

import asyncio
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Annotated

import click
import typer

from merqli import __version__
from merqli.cli.connect_cmds import register as _register_connect
from merqli.cli.i18n import t
from merqli.core import offline
from merqli.core.check import report_markdown, run_check
from merqli.init import FRAMEWORKS, InitOptions
from merqli.listen import Listener
from merqli.match import PRODUCT_CATEGORIES, Answers
from merqli.match.data import ENTITY_TYPES
from merqli.messages import LANGS, normalize_lang
from merqli.testing import SIGNING_PROVIDERS

app = typer.Typer(
    name="merqli",
    help="Merqli: billing SDK and compliance helpers for indie founders.",
    no_args_is_help=True,
    add_completion=False,
)


@app.callback()
def main() -> None:
    """Merqli command line interface."""


@app.command()
def version() -> None:
    """Print the installed Merqli version."""
    typer.echo(__version__)


def _price_minor(text: str) -> int:
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise typer.BadParameter(f"not a number: {text!r}") from exc
    minor = (value * 100).to_integral_value()
    if minor <= 0 or minor != value * 100:
        raise typer.BadParameter("price must be positive with at most two decimals")
    return int(minor)


def _ask_missing(
    country: str | None, entity: str | None, sells: list[str]
) -> tuple[str | None, str | None, list[str]]:
    """Prompt for skipped answers, only when a person is at the keyboard."""
    if not sys.stdin.isatty():
        return country, entity, sells
    if country is None:
        country = typer.prompt("Country (2-letter code, blank to skip)", default="") or None
    if entity is None:
        entity = (
            typer.prompt(f"Business type ({'/'.join(ENTITY_TYPES)}, blank to skip)", default="")
            or None
        )
    if not sells:
        text = typer.prompt(
            f"What do you sell? ({', '.join(PRODUCT_CATEGORIES)}; comma separated, blank to skip)",
            default="",
        )
        sells = [p.strip() for p in text.split(",") if p.strip()]
    return country, entity, sells


def _ask_tax(as_json: bool) -> str:
    """Ask who handles VAT only when a person is at the keyboard; otherwise "unsure"."""
    if as_json or not sys.stdin.isatty():
        return "unsure"
    answer: str = typer.prompt(
        "Who handles VAT and sales tax? mor = the provider (Merchant of Record), "
        "self = you (payment processor), unsure",
        default="unsure",
    )
    return answer


@app.command()
def check(
    url: Annotated[str | None, typer.Argument(help="Your site, for the readiness scan.")] = None,
    country: Annotated[str | None, typer.Option(help="Your country, ISO alpha-2 (PL, NO).")] = None,
    entity: Annotated[str | None, typer.Option(help="individual, sole_trader or company.")] = None,
    sells: Annotated[
        list[str] | None, typer.Option(help="What you sell. Repeat or comma separate.")
    ] = None,
    price: Annotated[str, typer.Option(help="Typical sale price, major units.")] = "29",
    currency: Annotated[str, typer.Option(help="Price currency.")] = "usd",
    billing: Annotated[str, typer.Option(help="one_time, subscription or both.")] = "both",
    license_keys: Annotated[bool, typer.Option(help="You need license keys.")] = False,
    tax: Annotated[
        str | None,
        typer.Option(
            "--tax",
            help="Who handles VAT and sales tax: mor (the provider), self (you) or unsure.",
        ),
    ] = None,
    monthly_sales: Annotated[
        str | None, typer.Option(help="under_20, 20_to_200 or over_200 sales a month.")
    ] = None,
    buyers: Annotated[
        str, typer.Option(help="mostly_home_country, eu or worldwide.")
    ] = "worldwide",
    processor_ok: Annotated[bool, typer.Option("--processor-ok", hidden=True)] = False,
    lang: Annotated[
        str, typer.Option(help="Output language: en, no, pl, sv or de (nb is accepted as no).")
    ] = "en",
    as_json: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
    insecure_allow_private_network: Annotated[
        bool, typer.Option("--insecure-allow-private-network", hidden=True)
    ] = False,
) -> None:
    """Find the payment providers you can use, and check your site against their review.

    Nothing is stored. Exit code 0 unless the scan itself could not run (2).
    """
    if lang.lower() != "nb" and lang not in LANGS:
        raise typer.BadParameter(f"lang must be one of {', '.join(LANGS)}")
    lang = normalize_lang(lang)
    flat = [p.strip() for chunk in sells or [] for p in chunk.split(",") if p.strip()]
    country, entity, flat = (
        _ask_missing(country, entity, flat) if not as_json else (country, entity, flat)
    )
    if tax is None:
        tax = "unsure" if processor_ok else _ask_tax(as_json)
    try:
        answers = Answers.model_validate(
            {
                "country": country,
                "entity": entity,
                "sells": tuple(flat),
                "price_minor": _price_minor(price),
                "currency": currency,
                "billing": billing,
                "needs_license_keys": license_keys,
                "tax_handling": tax,
                "monthly_sales": monthly_sales,
                "buyers": buyers,
            }
        )
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    report = asyncio.run(run_check(answers, url, allow_private=insecure_allow_private_network))
    if as_json:
        typer.echo(report.model_dump_json(indent=2))
    else:
        typer.echo(report_markdown(report, lang))
    if report.scan is not None and report.scan.error:
        raise typer.Exit(2)


_t = t


@app.command("init", help=_t("cli.init.help"))
def init_command(
    path: Annotated[Path, typer.Option(help="Project folder.")] = Path("."),
    framework: Annotated[str | None, typer.Option(help="fastapi, flask, django or asgi.")] = None,
    sor: Annotated[
        str | None, typer.Option("--sor", help="provider (Merchant of Record) or merchant.")
    ] = None,
    billing: Annotated[str | None, typer.Option(help="one_time, subscription or both.")] = None,
    licenses: Annotated[bool | None, typer.Option(help="You need license keys.")] = None,
    force: Annotated[bool, typer.Option(help="Overwrite files you changed.")] = False,
    dry_run: Annotated[bool, typer.Option(help="Print the plan and write nothing.")] = False,
    yes: Annotated[bool, typer.Option("--yes", help="Take defaults, ask nothing.")] = False,
) -> None:
    root = path.resolve()
    detected = offline.init_plan(root).detected
    ask = not yes and sys.stdin.isatty()
    if framework is None and len(detected) > 1 and ask:
        framework = typer.prompt(
            _t("cli.init.q.framework"), type=click.Choice(detected), default=detected[0]
        )
    if ask and sor is None:
        sor = typer.prompt(
            _t("cli.init.q.sor"), type=click.Choice(["provider", "merchant"]), default="provider"
        )
    if ask and billing is None:
        billing = typer.prompt(
            _t("cli.init.q.billing"),
            type=click.Choice(["one_time", "subscription", "both"]),
            default="both",
        )
    if ask and licenses is None:
        licenses = typer.confirm(_t("cli.init.q.licenses"), default=False)
    if framework is not None and framework not in (*FRAMEWORKS, "asgi"):
        raise typer.BadParameter("framework must be fastapi, flask, django or asgi")
    if (sor or "provider") not in ("provider", "merchant"):
        raise typer.BadParameter("sor must be provider or merchant")
    if (billing or "both") not in ("one_time", "subscription", "both"):
        raise typer.BadParameter("billing must be one_time, subscription or both")
    options = InitOptions(
        framework=framework,
        seller_of_record=sor or "provider",  # type: ignore[arg-type]
        billing=billing or "both",  # type: ignore[arg-type]
        licenses=bool(licenses),
        force=force,
    )
    if dry_run:
        plan = offline.init_plan(root, options)
    else:
        plan, changed = offline.init_apply(root, options)
    for item in plan.files:
        typer.echo(f"{item.action:<9} {item.path}")
    for key in plan.env_additions:
        typer.echo(f"{'add':<9} .env ({key})")
    for note in plan.notes:
        typer.echo(note)
    if dry_run:
        typer.echo(_t("cli.init.dry_run"))
        return
    kept = sum(1 for f in plan.files if f.action == "keep")
    typer.echo(_t("cli.init.done", count=len(changed)) if changed else _t("cli.init.unchanged"))
    if kept:
        typer.echo(_t("cli.init.kept", count=kept))
    typer.echo(f"\n{_t('cli.init.next')}:")
    for i, step in enumerate(plan.next_steps, 1):
        typer.echo(f"  {i}. {step}")


@app.command("simulate", help=_t("cli.simulate.help"))
def simulate_command(
    scenario: Annotated[str, typer.Argument(help="A scenario name, or all.")] = "purchase",
    url: Annotated[str | None, typer.Option(help="Webhook URL (default: from .merqli).")] = None,
    scheme: Annotated[
        str | None, typer.Option(help=f"Signature scheme: {', '.join(SIGNING_PROVIDERS)}.")
    ] = None,
    list_scenarios: Annotated[bool, typer.Option("--list", help="List scenarios.")] = False,
    path: Annotated[Path, typer.Option(help="Project folder.")] = Path("."),
) -> None:
    if list_scenarios:
        typer.echo(f"{_t('cli.simulate.scenarios')}:")
        for name, text in offline.SCENARIOS.items():
            typer.echo(f"  {name:<14} {text}")
        return
    try:
        target = offline.resolve_target(path.resolve(), url=url, scheme=scheme)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    if target is None:
        typer.echo(_t("cli.simulate.no_secret"), err=True)
        raise typer.Exit(2)
    try:
        results = offline.simulate(target, scenario)
    except KeyError:
        typer.echo(_t("cli.simulate.unknown", name=scenario), err=True)
        raise typer.Exit(2) from None
    typer.echo(_t("cli.simulate.url", url=target.url))
    ok = bad = unknown = 0
    for name, checks in results.items():
        typer.echo(f"\n{name}")
        for c in checks:
            mark = {True: "ok ", False: "FAIL", None: "?  "}[c.ok]
            typer.echo(f"  [{mark}] {c.label}: {c.detail}")
            ok += c.ok is True
            bad += c.ok is False
            unknown += c.ok is None
    typer.echo("\n" + _t("cli.simulate.summary", ok=ok, bad=bad, unknown=unknown))
    if unknown:
        typer.echo(_t("cli.simulate.unverified"))
    if bad:
        raise typer.Exit(1)


@app.command("listen", help=_t("cli.listen.help"))
def listen_command(
    port: Annotated[int, typer.Option(help="Port on 127.0.0.1.")] = 8787,
    scheme: Annotated[str | None, typer.Option(help="Signature scheme.")] = None,
    path: Annotated[Path, typer.Option(help="Project folder.")] = Path("."),
) -> None:
    root = path.resolve()
    target = offline.resolve_target(root, scheme=scheme)
    if target is None:
        typer.echo(_t("cli.listen.no_secret"), err=True)
        raise typer.Exit(2)
    listener = Listener(scheme=target.scheme, secret=target.secret, port=port, emit=typer.echo)
    typer.echo(_t("cli.listen.start", port=listener.port, scheme=target.scheme))
    try:
        listener.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        listener.stop()
        typer.echo(_t("cli.listen.stop"))


_register_connect(app)
