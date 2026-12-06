"""Portal deploy delegates, tested with a fake runner."""

from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest
from hac_tools.portal import (
    REQUIRED_KEYS,
    PortalError,
    PortalRequest,
    env_problems,
    parse_env_file,
    parse_token_file,
    run_portal_check,
    run_portal_down,
    run_portal_status,
    run_portal_up,
)
from hac_tools.public_check.model import CommandNotFoundError, CommandResult

USAGE = 2
REQUIRED_COUNT = 8
RESOLVED_COUNT = 4
SECRET_VALUE = "s3cr3t-value-xyz"
GOOD = {
    "HERMES_ACCESS_GATEWAY_URL": "http://host.docker.internal:8642",
    "HERMES_ACCESS_PORTAL_TOKEN": "op://v/i/credential",
    "CF_ACCESS_TEAM_DOMAIN": "https://t.cloudflareaccess.com",
    "CF_ACCESS_PORTAL_AUD": "aud1",
    "CF_ACCESS_ADMIN_AUD": "aud2",
    "ENTRA_TENANT_ID": "op://v/i/tenant_id",
    "ENTRA_CLIENT_ID": "op://v/i/username",
    "ENTRA_CLIENT_SECRET": "op://v/i/credential",
}


class FakeRunner:
    """Records calls; returns a fixed result."""

    def __init__(self, result: CommandResult | None = None, *, missing: bool = False) -> None:
        self.calls: list[tuple[list[str], Path, Mapping[str, str] | None, bool]] = []
        self.result = result or CommandResult(rc=0, stdout=SECRET_VALUE + "\n", stderr="")
        self.missing = missing

    def run(
        self, argv: Sequence[str], *, cwd: Path, env: Mapping[str, str] | None, capture: bool
    ) -> CommandResult:
        if self.missing:
            raise CommandNotFoundError(f"{argv[0]}: command not found")
        self.calls.append((list(argv), cwd, env, capture))
        return self.result


def env_path(root: Path) -> Path:
    return root / "home/.hermes/hermes-access-portal.env"


def write_env(root: Path, values: Mapping[str, str]) -> None:
    path = env_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "# comment\n\n" + "".join(f"{k}={v}\n" for k, v in values.items())
    path.write_text(text, encoding="utf-8")
    path.chmod(0o600)


def request(root: Path, token_file: Path | None = None) -> PortalRequest:
    return PortalRequest(
        root=root, base_env={"PATH": "/bin"}, env_file=env_path(root), op_token_file=token_file
    )


def test_parse_env_file_skips_comments_and_does_not_expand() -> None:
    assert parse_env_file("# c\n\nA=$HOME/x\nB = y=z\n") == {"A": "$HOME/x", "B": "y=z"}


def test_parse_env_file_rejects_garbage() -> None:
    with pytest.raises(PortalError, match="line 2"):
        parse_env_file("A=1\nnonsense\n")


def test_env_problems_clean() -> None:
    assert env_problems({**GOOD, "PORTAL_PORT": "8790"}) == []


def test_env_problems_missing_unknown_and_plain_secret() -> None:
    values = dict(GOOD)
    del values["CF_ACCESS_ADMIN_AUD"]
    values["EXTRA"] = "1"
    values["ENTRA_CLIENT_SECRET"] = "plain"
    problems = env_problems(values)
    assert "missing key: CF_ACCESS_ADMIN_AUD" in problems
    assert "unknown key: EXTRA" in problems
    assert any(p.startswith("ENTRA_CLIENT_SECRET") for p in problems)
    assert len(REQUIRED_KEYS) == REQUIRED_COUNT


def test_check_ok(tmp_path: Path) -> None:
    write_env(tmp_path, GOOD)
    assert run_portal_check(request(tmp_path), FakeRunner(), resolve=False).rc == 0


def test_check_flags_non_ref_secret(tmp_path: Path) -> None:
    write_env(tmp_path, {**GOOD, "HERMES_ACCESS_PORTAL_TOKEN": "plain"})
    out = run_portal_check(request(tmp_path), FakeRunner(), resolve=False)
    assert out.rc == 1
    assert any("HERMES_ACCESS_PORTAL_TOKEN" in line for line in out.err)


def test_check_missing_env_file_is_usage(tmp_path: Path) -> None:
    assert run_portal_check(request(tmp_path), FakeRunner(), resolve=False).rc == USAGE


def test_check_resolve_prints_lengths_only(tmp_path: Path) -> None:
    write_env(tmp_path, GOOD)
    runner = FakeRunner()
    out = run_portal_check(request(tmp_path), runner, resolve=True)
    text = "\n".join((*out.out, *out.err))
    assert out.rc == 0
    assert f"ENTRA_CLIENT_SECRET: ok ({len(SECRET_VALUE)} chars)" in text
    assert SECRET_VALUE not in text
    assert runner.calls[0][0] == ["op", "read", "op://v/i/credential"]
    assert len(runner.calls) == RESOLVED_COUNT


def test_check_resolve_failure_is_reported(tmp_path: Path) -> None:
    write_env(tmp_path, GOOD)
    runner = FakeRunner(CommandResult(rc=1, stdout="", stderr="boom"))
    out = run_portal_check(request(tmp_path), runner, resolve=True)
    assert out.rc == 1
    assert any("op read failed" in line for line in out.err)


def test_check_resolve_without_op_is_usage(tmp_path: Path) -> None:
    write_env(tmp_path, GOOD)
    assert run_portal_check(request(tmp_path), FakeRunner(missing=True), resolve=True).rc == USAGE


def test_up_argv_and_token_in_env_only(tmp_path: Path) -> None:
    token_file = tmp_path / "tok"
    token_file.write_text("# x\nexport OP_SERVICE_ACCOUNT_TOKEN='tok-123'\n", encoding="utf-8")
    runner = FakeRunner()
    out = run_portal_up(request(tmp_path, token_file), runner)
    argv, cwd, env, capture = runner.calls[0]
    assert out.rc == 0
    assert cwd == tmp_path
    assert not capture
    assert argv == [
        "op",
        "run",
        "--env-file",
        str(env_path(tmp_path)),
        "--",
        "docker",
        "compose",
        "--env-file",
        str(env_path(tmp_path)),
        "-f",
        str(tmp_path / "portal/deploy/compose.yml"),
        "--project-directory",
        str(tmp_path / "portal/deploy"),
        "up",
        "-d",
        "--force-recreate",
        "--wait",
    ]
    assert not any("tok-123" in a for a in argv)
    assert env == {"PATH": "/bin", "OP_SERVICE_ACCOUNT_TOKEN": "tok-123"}


def test_up_without_token_file_inherits_env(tmp_path: Path) -> None:
    runner = FakeRunner()
    run_portal_up(request(tmp_path), runner)
    assert runner.calls[0][2] is None


def test_resolve_passes_token_via_env(tmp_path: Path) -> None:
    write_env(tmp_path, GOOD)
    token_file = tmp_path / "tok"
    token_file.write_text("export OP_SERVICE_ACCOUNT_TOKEN=abc\n", encoding="utf-8")
    runner = FakeRunner()
    run_portal_check(request(tmp_path, token_file), runner, resolve=True)
    assert all(c[2] == {"PATH": "/bin", "OP_SERVICE_ACCOUNT_TOKEN": "abc"} for c in runner.calls)
    assert all("abc" not in " ".join(c[0]) for c in runner.calls)


def test_down_and_status_argv(tmp_path: Path) -> None:
    runner = FakeRunner()
    run_portal_down(request(tmp_path), runner)
    run_portal_status(request(tmp_path), runner)
    base = [
        "docker",
        "compose",
        "--env-file",
        str(env_path(tmp_path)),
        "-f",
        str(tmp_path / "portal/deploy/compose.yml"),
        "--project-directory",
        str(tmp_path / "portal/deploy"),
    ]
    assert runner.calls[0][0] == [*base, "down"]
    assert runner.calls[1][0] == [*base, "ps"]


@pytest.mark.parametrize("content", ["", "FOO=1\n", "export OP_SERVICE_ACCOUNT_TOKEN=\n"])
def test_parse_token_file_errors(content: str) -> None:
    with pytest.raises(PortalError):
        parse_token_file(content)


def test_token_file_missing_is_usage(tmp_path: Path) -> None:
    assert run_portal_up(request(tmp_path, tmp_path / "nope"), FakeRunner()).rc == USAGE


def test_bad_token_file_is_usage(tmp_path: Path) -> None:
    token_file = tmp_path / "tok"
    token_file.write_text("nothing\n", encoding="utf-8")
    runner = FakeRunner()
    assert run_portal_up(request(tmp_path, token_file), runner).rc == USAGE
    assert runner.calls == []
