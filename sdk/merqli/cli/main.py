"""Merqli command line interface. Commands are added milestone by milestone."""

import typer

from merqli import __version__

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
