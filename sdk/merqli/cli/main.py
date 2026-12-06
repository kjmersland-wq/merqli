"""Merqli command line interface. Commands are added milestone by milestone."""

import asyncio
import sys
from decimal import Decimal, InvalidOperation
from typing import Annotated

import typer

from merqli import __version__
from merqli.core.check import report_markdown, run_check
from merqli.match import PRODUCT_CATEGORIES, Answers
from merqli.match.data import ENTITY_TYPES
from merqli.messages import LANGS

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
    processor_ok: Annotated[
        bool, typer.Option(help="Also rank processors (you handle VAT yourself).")
    ] = False,
    lang: Annotated[str, typer.Option(help="Output language: en or nb.")] = "en",
    as_json: Annotated[bool, typer.Option("--json", help="Machine-readable output.")] = False,
    insecure_allow_private_network: Annotated[
        bool, typer.Option("--insecure-allow-private-network", hidden=True)
    ] = False,
) -> None:
    """Find the payment providers you can use, and check your site against their review.

    Nothing is stored. Exit code 0 unless the scan itself could not run (2).
    """
    if lang not in LANGS:
        raise typer.BadParameter(f"lang must be one of {', '.join(LANGS)}")
    flat = [p.strip() for chunk in sells or [] for p in chunk.split(",") if p.strip()]
    country, entity, flat = (
        _ask_missing(country, entity, flat) if not as_json else (country, entity, flat)
    )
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
                "wants_mor": not processor_ok,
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
