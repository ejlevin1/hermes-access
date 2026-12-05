from hermes_access_cli.cli.main import app, version_text
from typer.testing import CliRunner


def test_version_delegate() -> None:
    assert version_text().startswith("hermes-access ")


def test_version_command() -> None:
    result = CliRunner().invoke(app, ["version", "--short"])
    assert result.exit_code == 0
    assert result.output.strip()
