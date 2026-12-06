"""Portal deploy delegates: env-file check and docker compose wrappers (no Typer here)."""

import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from hac_tools.public_check.model import CommandNotFoundError, CommandResult

REPO_ROOT = Path(__file__).resolve().parents[3]
COMPOSE_FILE = Path("portal/deploy/compose.yml")
PROJECT_DIR = Path("portal/deploy")
TOKEN_VAR = "OP_SERVICE_ACCOUNT_TOKEN"
SECRET_KEYS = ("HERMES_ACCESS_PORTAL_TOKEN", "ENTRA_CLIENT_SECRET")
REQUIRED_KEYS = (
    "HERMES_ACCESS_GATEWAY_URL",
    "HERMES_ACCESS_PORTAL_TOKEN",
    "CF_ACCESS_TEAM_DOMAIN",
    "CF_ACCESS_PORTAL_AUD",
    "CF_ACCESS_ADMIN_AUD",
    "ENTRA_TENANT_ID",
    "ENTRA_CLIENT_ID",
    "ENTRA_CLIENT_SECRET",
)
OPTIONAL_KEYS = ("PORTAL_PORT",)
OP_PREFIX = "op://"


class PortalError(Exception):
    """A portal command cannot run (bad input file, missing program)."""


class Runner(Protocol):
    """Port: run an external command; `capture=False` lets it use the terminal."""

    def run(
        self, argv: Sequence[str], *, cwd: Path, env: Mapping[str, str] | None, capture: bool
    ) -> CommandResult:
        """Run `argv` in `cwd` with the full child environment `env` (None = inherit)."""
        ...


class SubprocessPortalRunner:
    """Runs commands with subprocess (no shell)."""

    def run(
        self, argv: Sequence[str], *, cwd: Path, env: Mapping[str, str] | None, capture: bool
    ) -> CommandResult:
        """Run `argv`; raise CommandNotFoundError if the program is missing."""
        try:
            done = subprocess.run(
                list(argv),
                cwd=cwd,
                env=None if env is None else dict(env),
                capture_output=capture,
                text=True,
                errors="replace",
                check=False,
            )
        except FileNotFoundError as exc:
            msg = f"{argv[0]}: command not found"
            raise CommandNotFoundError(msg) from exc
        return CommandResult(rc=done.returncode, stdout=done.stdout or "", stderr=done.stderr or "")


@dataclass(frozen=True)
class PortalRequest:
    """Inputs shared by every portal command."""

    root: Path
    base_env: Mapping[str, str]
    env_file: Path  # located by hac_tools.portal_env (absolute, mode 0600)
    op_token_file: Path | None = None


@dataclass(frozen=True)
class Outcome:
    """Exit code plus the lines to print (stdout, stderr)."""

    rc: int
    out: tuple[str, ...] = ()
    err: tuple[str, ...] = ()


def parse_env_file(text: str) -> dict[str, str]:
    """Parse KEY=VALUE lines; `#` lines and blanks skipped, no expansion, no quote handling."""
    values: dict[str, str] = {}
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        key = key.strip()
        if not sep or not key:
            msg = f"line {number}: expected KEY=VALUE"
            raise PortalError(msg)
        values[key] = value.strip()
    return values


def parse_token_file(text: str) -> str:
    """Return the token of an `export OP_SERVICE_ACCOUNT_TOKEN=...` file."""
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("export "):
            line = line.removeprefix("export ").strip()
        key, sep, value = line.partition("=")
        if sep and key.strip() == TOKEN_VAR:
            token = value.strip().strip("'\"")
            if not token:
                msg = f"{TOKEN_VAR} is empty in the token file"
                raise PortalError(msg)
            return token
    msg = f"no {TOKEN_VAR} assignment in the token file"
    raise PortalError(msg)


def env_problems(values: Mapping[str, str]) -> list[str]:
    """Missing and unknown keys, and secrets that are not op:// references."""
    problems = [f"missing key: {key}" for key in REQUIRED_KEYS if key not in values]
    known = {*REQUIRED_KEYS, *OPTIONAL_KEYS}
    problems += [f"unknown key: {key}" for key in values if key not in known]
    problems += [
        f"{key}: secret must be an {OP_PREFIX} reference"
        for key in SECRET_KEYS
        if key in values and not values[key].startswith(OP_PREFIX)
    ]
    return problems


def _resolve(root: Path, path: Path) -> Path:
    return path.expanduser() if path.expanduser().is_absolute() else root / path


def _read(path: Path, what: str) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        msg = f"cannot read {what} {path}: {exc.strerror}"
        raise PortalError(msg) from exc


def _child_env(request: PortalRequest) -> Mapping[str, str] | None:
    if request.op_token_file is None:
        return None
    token = parse_token_file(_read(_resolve(request.root, request.op_token_file), "token file"))
    return {**request.base_env, TOKEN_VAR: token}


def _compose(request: PortalRequest, *args: str) -> list[str]:
    # An explicit --env-file stops compose from reading a `.env` in the project directory (the checkout).
    # Under `op run` the resolved values are in the process env, which wins over the file's op:// text.
    return [
        "docker",
        "compose",
        "--env-file",
        str(_resolve(request.root, request.env_file)),
        "-f",
        str(request.root / COMPOSE_FILE),
        "--project-directory",
        str(request.root / PROJECT_DIR),
        *args,
    ]


def _usage(exc: PortalError) -> Outcome:
    return Outcome(2, err=(f"portal: {exc}",))


def run_portal_check(request: PortalRequest, runner: Runner, *, resolve: bool) -> Outcome:
    """Check the env file; with `resolve`, read each op:// value via `op read` and print its length only."""
    try:
        values = parse_env_file(_read(_resolve(request.root, request.env_file), "env file"))
        child_env = _child_env(request) if resolve else None
    except PortalError as exc:
        return _usage(exc)
    problems = env_problems(values)
    out: list[str] = []
    if resolve:
        for key, value in values.items():
            if not value.startswith(OP_PREFIX):
                continue
            try:
                done = runner.run(["op", "read", value], cwd=request.root, env=child_env, capture=True)
            except CommandNotFoundError as exc:
                return _usage(PortalError(str(exc)))
            if done.rc != 0:
                problems.append(f"{key}: op read failed (exit {done.rc})")
            else:
                out.append(f"{key}: ok ({len(done.stdout.rstrip(chr(10)))} chars)")
    if problems:
        return Outcome(1, tuple(out), tuple(f"portal check: {p}" for p in problems))
    return Outcome(0, (*out, "portal check: ok"))


def _run_command(
    request: PortalRequest, runner: Runner, argv: Sequence[str], env: Mapping[str, str] | None
) -> Outcome:
    try:
        done = runner.run(argv, cwd=request.root, env=env, capture=False)
    except CommandNotFoundError as exc:
        return _usage(PortalError(str(exc)))
    return Outcome(done.rc)


def run_portal_up(request: PortalRequest, runner: Runner) -> Outcome:
    """Start the portal with secrets resolved by `op run` (token only in the child env)."""
    try:
        env = _child_env(request)
        env_file = _resolve(request.root, request.env_file)
    except PortalError as exc:
        return _usage(exc)
    argv = [
        "op",
        "run",
        "--env-file",
        str(env_file),
        "--",
        *_compose(request, "up", "-d", "--force-recreate", "--wait"),
    ]
    return _run_command(request, runner, argv, env)


def run_portal_down(request: PortalRequest, runner: Runner) -> Outcome:
    """Stop and remove the portal project."""
    return _run_command(request, runner, _compose(request, "down"), None)


def run_portal_status(request: PortalRequest, runner: Runner) -> Outcome:
    """Show the portal project's containers."""
    return _run_command(request, runner, _compose(request, "ps"), None)
