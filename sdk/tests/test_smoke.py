from typer.testing import CliRunner

import merqli
from merqli.cli import app

runner = CliRunner()


def test_version_constant() -> None:
    assert merqli.__version__ == "0.0.1"


def test_cli_version_command() -> None:
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == merqli.__version__
