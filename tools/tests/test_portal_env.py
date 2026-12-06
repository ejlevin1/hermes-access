"""Host env file location, legacy fallback, mode check, and compose never reading the checkout `.env`."""

import os
import shutil
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest
from hac_tools import cli
from hac_tools.portal import PortalError, PortalRequest, run_portal_status, run_portal_up
from hac_tools.portal_env import EnvFileLookup, locate_env_file
from hac_tools.public_check.model import CommandResult
from typer.testing import CliRunner

REPO = Path(__file__).resolve().parents[2]
MARKER = "plaintext-value-marker"
USAGE = 2
GOOD_TEXT = (
    "HERMES_ACCESS_GATEWAY_URL=http://host.docker.internal:8642\n"
    "HERMES_ACCESS_PORTAL_TOKEN=op://v/i/credential\n"
    "CF_ACCESS_TEAM_DOMAIN=https://t.cloudflareaccess.com\n"
    "CF_ACCESS_PORTAL_AUD=aud1\n"
    "CF_ACCESS_ADMIN_AUD=aud2\n"
    "ENTRA_TENANT_ID=op://v/i/tenant_id\n"
    "ENTRA_CLIENT_ID=op://v/i/username\n"
    "ENTRA_CLIENT_SECRET=op://v/i/credential\n"
)

DIGEST = "sha256:" + "a" * 64
IMAGE = "ghcr.io/ejlevin1/hermes-access-portal:v0.0.0"


class Recorder:
    """Records argv; returns success."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def run(
        self, argv: Sequence[str], *, cwd: Path, env: Mapping[str, str] | None, capture: bool
    ) -> CommandResult:
        del cwd, env, capture
        self.calls.append(list(argv))
        return CommandResult(rc=0, stdout=f"Digest:    {DIGEST}\n", stderr="")


def write(path: Path, text: str = GOOD_TEXT, mode: int = 0o600) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(mode)
    return path


def lookup(tmp_path: Path, **kw: object) -> EnvFileLookup:
    base: dict[str, object] = {
        "pwd_home": tmp_path / "pwdhome",
        "cwd": tmp_path / "cwd",
        "root": tmp_path / "checkout",
    }
    return EnvFileLookup(**{**base, **kw})  # pyright: ignore[reportArgumentType]


def new_file(home: Path) -> Path:
    return home / ".hermes/hermes-access-portal.env"


def legacy_file(tmp_path: Path) -> Path:
    return tmp_path / "checkout/portal/deploy/.env"


def test_default_is_under_real_home_first(tmp_path: Path) -> None:
    real = write(new_file(tmp_path / "real"))
    write(new_file(tmp_path / "pwdhome"))
    choice = locate_env_file(lookup(tmp_path, real_home=str(tmp_path / "real")))
    assert choice.path == real
    assert choice.warning is None


def test_default_falls_back_to_pwd_home(tmp_path: Path) -> None:
    pwd_file = write(new_file(tmp_path / "pwdhome"))
    assert locate_env_file(lookup(tmp_path)).path == pwd_file


def test_env_var_wins_over_default_and_expands_real_home(tmp_path: Path) -> None:
    write(new_file(tmp_path / "real"))
    chosen = write(tmp_path / "real/elsewhere.env")
    found = locate_env_file(lookup(tmp_path, env_value="~/elsewhere.env", real_home=str(tmp_path / "real")))
    assert found.path == chosen


def test_explicit_wins_over_env_var_and_is_cwd_relative(tmp_path: Path) -> None:
    chosen = write(tmp_path / "cwd/x.env")
    write(tmp_path / "var.env")
    found = locate_env_file(lookup(tmp_path, explicit=Path("x.env"), env_value=str(tmp_path / "var.env")))
    assert found.path == chosen


def test_new_file_wins_over_legacy(tmp_path: Path) -> None:
    new = write(new_file(tmp_path / "pwdhome"))
    write(legacy_file(tmp_path))
    choice = locate_env_file(lookup(tmp_path))
    assert (choice.path, choice.warning) == (new, None)


def test_legacy_fallback_warns_with_new_path_and_move_command(tmp_path: Path) -> None:
    legacy = write(legacy_file(tmp_path))
    choice = locate_env_file(lookup(tmp_path))
    new = new_file(tmp_path / "pwdhome")
    assert choice.path == legacy
    assert choice.warning is not None
    assert str(new) in choice.warning
    assert f"install -m 600 {legacy} {new}" in choice.warning


def test_missing_both_is_a_clear_error(tmp_path: Path) -> None:
    with pytest.raises(PortalError, match="no portal env file") as info:
        locate_env_file(lookup(tmp_path))
    assert str(new_file(tmp_path / "pwdhome")) in str(info.value)
    assert str(legacy_file(tmp_path)) in str(info.value)


def test_explicit_missing_does_not_fall_back(tmp_path: Path) -> None:
    write(legacy_file(tmp_path))
    with pytest.raises(PortalError, match="not found"):
        locate_env_file(lookup(tmp_path, explicit=Path("nope.env")))


@pytest.mark.parametrize("mode", [0o640, 0o604, 0o644, 0o660])
def test_group_or_world_readable_is_refused(tmp_path: Path, mode: int) -> None:
    write(new_file(tmp_path / "pwdhome"), f"ENTRA_CLIENT_SECRET={MARKER}\n", mode)
    with pytest.raises(PortalError, match="must be 0600") as info:
        locate_env_file(lookup(tmp_path))
    assert MARKER not in str(info.value)


def test_legacy_fallback_is_mode_checked_too(tmp_path: Path) -> None:
    write(legacy_file(tmp_path), mode=0o644)
    with pytest.raises(PortalError, match="must be 0600"):
        locate_env_file(lookup(tmp_path))


def test_compose_gets_the_located_file_explicitly(tmp_path: Path) -> None:
    new = write(new_file(tmp_path / "pwdhome"))
    write(legacy_file(tmp_path))
    found = locate_env_file(lookup(tmp_path)).path
    req = PortalRequest(root=tmp_path / "checkout", base_env={}, env_file=found, image=IMAGE)
    runner = Recorder()
    run_portal_up(req, runner)
    run_portal_status(req, runner)
    for argv in runner.calls[1:]:  # [0] is the image digest lookup
        compose = argv.index("compose")
        assert argv[compose + 1 : compose + 3] == ["--env-file", str(new)]
        assert str(legacy_file(tmp_path)) not in argv


@pytest.mark.adapter
@pytest.mark.skipif(shutil.which("docker") is None, reason="docker not installed")
def test_real_compose_ignores_checkout_env_when_new_file_exists(tmp_path: Path) -> None:
    checkout = tmp_path / "checkout"
    shutil.copytree(REPO / "portal/deploy", checkout / "portal/deploy", ignore=shutil.ignore_patterns(".env"))
    write(legacy_file(tmp_path), GOOD_TEXT + "PORTAL_PORT=1111\n")
    new = write(new_file(tmp_path / "pwdhome"))
    found = locate_env_file(lookup(tmp_path)).path
    req = PortalRequest(root=checkout, base_env={}, env_file=found, image=IMAGE)
    runner = Recorder()
    run_portal_status(req, runner)
    argv = [*runner.calls[0][:-1], "config"]
    env = {**os.environ, "PORTAL_IMAGE": IMAGE}
    done = subprocess.run(argv, cwd=checkout, env=env, capture_output=True, text=True, check=True)
    assert 'published: "8790"' in done.stdout
    assert "1111" not in done.stdout
    assert str(new) in argv


def invoke(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *args: str) -> tuple[int, str]:
    monkeypatch.setattr(cli, "REPO_ROOT", tmp_path / "checkout")
    monkeypatch.setenv("HERMES_REAL_HOME", str(tmp_path / "real"))
    monkeypatch.delenv("HERMES_ACCESS_PORTAL_ENV", raising=False)
    result = CliRunner().invoke(cli.app, ["portal", "check", *args])
    return result.exit_code, result.output


def test_cli_uses_real_home_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write(new_file(tmp_path / "real"), GOOD_TEXT.replace("op://v/i/credential", MARKER))
    code, output = invoke(tmp_path, monkeypatch)
    assert code == 1
    assert "HERMES_ACCESS_PORTAL_TOKEN: secret must be an op:// reference" in output
    assert MARKER not in output


def test_cli_legacy_fallback_warns_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write(legacy_file(tmp_path), GOOD_TEXT)
    code, output = invoke(tmp_path, monkeypatch)
    assert code == 0
    assert output.count("legacy env file") == 1
    assert "install -m 600" in output


def test_cli_refusals_never_print_values(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write(new_file(tmp_path / "real"), f"ENTRA_CLIENT_SECRET={MARKER}\n", 0o644)
    code, output = invoke(tmp_path, monkeypatch)
    assert code == USAGE
    assert "must be 0600" in output
    assert MARKER not in output


def test_cli_missing_both_is_usage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    code, output = invoke(tmp_path, monkeypatch)
    assert code == USAGE
    assert "no portal env file" in output


def test_compose_bakes_in_no_env_file_secrets_or_host_paths() -> None:
    text = (REPO / "portal/deploy/compose.yml").read_text(encoding="utf-8")
    body = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    assert "env_file" not in body
    assert "op://" not in body
    mounts = [line.strip().removeprefix("- ") for line in body.splitlines() if ":/" in line and "./" in line]
    assert not mounts  # no bind mounts left: the cache is the named volume portal-cache:/data
    assert "portal-cache:/data" in body
    assert all(m.startswith("./") for m in mounts)
    assert "~" not in body
    assert "/Users/" not in body
    assert "/home/" not in body
