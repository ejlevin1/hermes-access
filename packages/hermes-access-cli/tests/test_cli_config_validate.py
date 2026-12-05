"""``config`` and ``validate`` wiring on tmp dirs (adapter tests) and the pure parsers."""

import json
import stat
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml
from hermes_access_cli.adapters.memory import InMemoryAdmin
from hermes_access_cli.app import config_target, load_config
from hermes_access_cli.cli.main import app
from hermes_access_cli.cli.parse import (
    parse_action,
    parse_context,
    parse_resource,
    parse_since,
    parse_value,
)
from hermes_access_cli.domain.errors import InputError
from hermes_access_cli.domain.runtime import Runtime
from typer.testing import CliRunner, Result

pytestmark = pytest.mark.adapter


def no_admin(_path: Path | None) -> object:
    raise AssertionError("this command must not build the admin")


@pytest.fixture
def real(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, admin: InMemoryAdmin) -> Runtime:
    monkeypatch.delenv("HERMES_ACCESS_CONFIG", raising=False)
    monkeypatch.setenv("HERMES_REAL_HOME", str(tmp_path / "home"))
    return Runtime(
        admin=lambda _p: admin,
        load_config=load_config,
        config_target=config_target,
        now=lambda: datetime(2026, 1, 1, tzinfo=UTC),
        user=lambda: "op",
    )


def invoke(real: Runtime, *args: str) -> Result:
    return CliRunner().invoke(app, list(args), obj=real)


def test_config_init_writes_relative_paths_0600(real: Runtime, tmp_path: Path) -> None:
    target = tmp_path / "etc" / "access.yaml"
    result = invoke(real, "config", "init", "--config", str(target))
    assert result.exit_code == 0
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    data = yaml.safe_load(target.read_text())
    assert data["v"] == 1
    paths = [data["store"]["path"], data["snapshot"]["source"]["path"]]
    paths += [s["path"] for s in data["snapshot"]["sinks"]]
    assert all(not Path(p).is_absolute() for p in paths)


def test_config_init_global_option_and_default_location(real: Runtime, tmp_path: Path) -> None:
    target = tmp_path / "global.yaml"
    assert invoke(real, "--config", str(target), "config", "init").exit_code == 0
    assert target.exists()
    assert invoke(real, "config", "init").exit_code == 0
    assert (tmp_path / "home" / ".hermes" / "hermes-access-control.yaml").exists()


def test_config_init_refuses_overwrite_without_force(real: Runtime, tmp_path: Path) -> None:
    target = tmp_path / "access.yaml"
    target.write_text("keep")
    result = invoke(real, "config", "init", "--config", str(target))
    assert result.exit_code == 2
    assert target.read_text() == "keep"
    assert invoke(real, "config", "init", "--config", str(target), "--force").exit_code == 0
    assert stat.S_IMODE(target.stat().st_mode) == 0o600


def test_config_show_prints_absolute_paths(real: Runtime, tmp_path: Path) -> None:
    target = tmp_path / "access.yaml"
    invoke(real, "config", "init", "--config", str(target))
    result = invoke(real, "--config", str(target), "config", "show", "--format", "json")
    assert result.exit_code == 0
    shown = json.loads(result.output)
    assert shown["settings"]["store"]["path"] == str(tmp_path / "hermes-access.db")


def test_config_validate_ok_and_bad_mode(real: Runtime, tmp_path: Path) -> None:
    target = tmp_path / "access.yaml"
    invoke(real, "config", "init", "--config", str(target))
    assert invoke(real, "--config", str(target), "config", "validate").exit_code == 0
    target.chmod(0o644)
    result = invoke(real, "--config", str(target), "config", "validate")
    assert result.exit_code == 1
    assert "0600" in result.output


def test_missing_or_invalid_config_is_usage_error(real: Runtime, tmp_path: Path) -> None:
    result = invoke(real, "--config", str(tmp_path / "nope.yaml"), "config", "show")
    assert result.exit_code == 2
    assert "error:" in result.output
    assert "Traceback" not in result.output
    bad = tmp_path / "bad.yaml"
    bad.write_text("v: 1\nunknown: true\n")
    assert invoke(real, "--config", str(bad), "config", "validate").exit_code == 2


def test_validate_config_command(real: Runtime, tmp_path: Path) -> None:
    target = tmp_path / "access.yaml"
    invoke(real, "config", "init", "--config", str(target))
    assert invoke(real, "validate", "config", str(target)).exit_code == 0


MANIFEST = {
    "v": 1,
    "app": "example-app",
    "namespace": "ExampleApp",
    "schema": (
        "namespace ExampleApp {\n"
        '  action "open" appliesTo { principal: [Hermes::User], resource: [Hermes::Profile] };\n'
        "}\n"
    ),
    "default_policies": [
        {
            "id": "example-app-open",
            "text": 'permit(principal, action == ExampleApp::Action::"open", resource);',
        }
    ],
    "tests": [],
}


def test_validate_manifest_offline_needs_no_store_or_config(real: Runtime, tmp_path: Path) -> None:
    offline = Runtime(
        admin=no_admin,  # pyright: ignore[reportArgumentType]
        load_config=real.load_config,
        config_target=real.config_target,
        now=real.now,
        user=real.user,
    )
    path = tmp_path / "manifest.yaml"
    path.write_text(json.dumps(MANIFEST))
    result = invoke(offline, "validate", "manifest", str(path), "--offline", "--format", "json")
    assert result.exit_code == 0, result.output
    assert json.loads(result.output) == {"issues": []}


def test_validate_manifest_invalid_exit_1(real: Runtime, tmp_path: Path) -> None:
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps({**MANIFEST, "namespace": "Other"}))
    result = invoke(real, "validate", "manifest", str(path), "--offline")
    assert result.exit_code == 1
    assert result.exception is None or isinstance(result.exception, SystemExit)
    assert "Traceback" not in result.output


def test_parse_resource_and_action() -> None:
    assert parse_resource("profile:assistant").cedar() == 'Hermes::Profile::"assistant"'
    assert parse_resource('Hermes::Board::"ops"').id == "ops"
    assert parse_action("profile.view").cedar() == 'Hermes::Action::"profile.view"'
    with pytest.raises(InputError):
        parse_resource("nonsense")
    with pytest.raises(InputError):
        parse_action('not "an" action')


def test_parse_context_since_value() -> None:
    assert parse_context(["a=1", "b=x=y"]) == {"a": "1", "b": "x=y"}
    with pytest.raises(InputError):
        parse_context(["nokey"])
    now = datetime(2026, 1, 10, tzinfo=UTC)
    assert parse_since("12h", now) == datetime(2026, 1, 9, 12, tzinfo=UTC)
    assert parse_since("2026-01-01", now) == datetime(2026, 1, 1, tzinfo=UTC)
    assert parse_value("true") is True
    assert parse_value("hello") == "hello"
    assert parse_value('["a"]') == ["a"]
