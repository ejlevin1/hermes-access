"""Repo tooling CLI (`./hacdev`). One subcommand per task; commands only parse and call plain delegates."""

import os
import pwd
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, cast

import typer

from hac_tools.portal import (
    REPO_ROOT,
    Outcome,
    PortalError,
    PortalRequest,
    SubprocessPortalRunner,
    run_portal_check,
    run_portal_down,
    run_portal_status,
    run_portal_up,
)
from hac_tools.portal_env import ENV_VAR, REAL_HOME_VAR, EnvFileLookup, locate_env_file
from hac_tools.public_check.check import run_public_check
from hac_tools.public_check.fetcher import UrllibFetcher
from hac_tools.public_check.install_gitleaks import (
    InstallError,
    append_github_path,
    detect_target,
    install_gitleaks,
)
from hac_tools.public_check.model import CommandNotFoundError, Mode, Request, Result
from hac_tools.public_check.runner import SubprocessRunner
from hac_tools.release import ReleaseRequest, check_release
from hac_tools.release_config import ReleaseConfigRequest, check_release_config
from hac_tools.release_pr_lock import LockOutcome, ReleasePrLockRequest, release_pr_lock

app = typer.Typer(no_args_is_help=True, add_completion=False)

# typer.Option's overloads are partially unknown to basedpyright; a typed alias keeps strict mode clean.
_option = cast("Callable[..., object]", typer.Option)


@app.callback()
def main() -> None:
    """hermes-access repo tooling (public-check, perf, smoke, release-notes arrive with build hacc1)."""


def run_where(*, args: list[str]) -> None:
    """Delegate: print the caller's cwd and args (entrypoint self-test)."""
    typer.echo(f"cwd={Path.cwd()}")
    typer.echo(f"args={args!r}")


@app.command()
def where(args: Annotated[list[str] | None, typer.Argument()] = None) -> None:
    """Print the caller's working directory and the args received (entrypoint self-test)."""
    run_where(args=args or [])


def run_public_check_cmd(*, request: Request) -> Result:
    """Delegate: run public-check in the cwd (account home from the passwd db: Hermes overrides HOME)."""
    return run_public_check(
        request,
        runner=SubprocessRunner(),
        env=os.environ,
        account_home=Path(pwd.getpwuid(os.getuid()).pw_dir),
        cwd=Path.cwd(),
    )


def _selected_mode(
    *, staged: bool, revs: str | None, everything: bool, history: bool, pre_push: bool
) -> Mode:
    chosen = [
        mode
        for mode, on in (
            (Mode.STAGED, staged),
            (Mode.RANGE, revs is not None),
            (Mode.ALL, everything),
            (Mode.HISTORY, history),
            (Mode.PRE_PUSH, pre_push),
        )
        if on
    ]
    if len(chosen) > 1:
        typer.echo("public-check: choose one of --staged, --range, --all, --history, --pre-push", err=True)
        raise typer.Exit(2)
    return chosen[0] if chosen else Mode.STAGED


@app.command("public-check")
def public_check(
    staged: Annotated[bool, typer.Option("--staged", help="Scan the staged diff (default).")] = False,
    range_: Annotated[str | None, typer.Option("--range", help="Scan `git log` REVS (word-split).")] = None,
    all_: Annotated[bool, typer.Option("--all", help="Scan the tracked tree.")] = False,
    history: Annotated[bool, typer.Option("--history", help="Scan every commit.")] = False,
    pre_push: Annotated[
        bool, typer.Option("--pre-push", help="Scan what git is about to push (stdin).")
    ] = False,
) -> None:
    """Keep secrets and machine details out of this public repo."""
    mode = _selected_mode(staged=staged, revs=range_, everything=all_, history=history, pre_push=pre_push)
    stdin = sys.stdin.read() if mode is Mode.PRE_PUSH else ""
    result = run_public_check_cmd(request=Request(mode=mode, revs=range_ or "", stdin=stdin))
    for line in result.out:
        typer.echo(line)
    for line in result.err:
        typer.echo(line, err=True)
    raise typer.Exit(result.rc)


def run_install_gitleaks(*, version: str, dest: Path, github_path: bool) -> Path:
    """Delegate: install gitleaks into `dest`; with `github_path`, append it to $GITHUB_PATH."""
    binary = install_gitleaks(UrllibFetcher(), detect_target(version), dest)
    target_file = os.environ.get("GITHUB_PATH")
    if github_path:
        if not target_file:
            msg = "install-gitleaks: --github-path needs GITHUB_PATH to be set"
            raise InstallError(msg)
        append_github_path(Path(target_file), dest)
    return binary


@app.command("install-gitleaks")
def install_gitleaks_cmd(
    version: Annotated[str, typer.Option("--version", help="gitleaks release, e.g. 8.30.1.")],
    dest: Annotated[Path, typer.Option("--dest", help="Directory for the binary.")],
    github_path: Annotated[bool, typer.Option("--github-path", help="Append DEST to $GITHUB_PATH.")] = False,
) -> None:
    """Download gitleaks, verify its sha256 and install it."""
    try:
        binary = run_install_gitleaks(version=version, dest=dest, github_path=github_path)
    except InstallError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"install-gitleaks: installed {binary}")


def run_release_check(*, request: ReleaseRequest) -> list[str]:
    """Delegate: problems of a release (tag, dist directory, plugin manifest)."""
    return check_release(request)


@app.command("release-check")
def release_check(
    tag: Annotated[str, typer.Option("--tag", help="Release tag, e.g. v0.1.0.")],
    dist: Annotated[Path, typer.Option("--dist", help="Directory holding the built dists.")] = Path("dist"),
    plugin_yaml: Annotated[Path, typer.Option("--plugin-yaml", help="Plugin manifest.")] = Path(
        "plugin/plugin.yaml"
    ),
) -> None:
    """Fail unless dist/ holds exactly the published packages at the tag version and plugin.yaml agrees."""
    problems = run_release_check(request=ReleaseRequest(tag=tag, dist=dist, plugin_yaml=plugin_yaml))
    for line in problems:
        typer.echo(f"release-check: {line}", err=True)
    if problems:
        raise typer.Exit(1)
    typer.echo(f"release-check: {tag} ok")


def run_release_config_check(*, request: ReleaseConfigRequest) -> list[str]:
    """Delegate: problems of the release-please wiring."""
    return check_release_config(request)


@app.command("release-config-check")
def release_config_check(
    root: Annotated[Path, typer.Option("--root", help="Repository root.")] = Path(),
) -> None:
    """Fail unless release-please config, manifest, plugin.yaml and the workflows agree."""
    problems = run_release_config_check(request=ReleaseConfigRequest(root=root))
    for line in problems:
        typer.echo(line, err=True)
    if problems:
        raise typer.Exit(1)
    typer.echo("release-config-check: ok")


def run_release_pr_lock(*, request: ReleasePrLockRequest) -> LockOutcome:
    """Delegate: re-lock the checked-out release PR branch and push uv.lock when it changed."""
    try:
        return release_pr_lock(request, SubprocessRunner())
    except CommandNotFoundError as exc:
        return LockOutcome(rc=1, err=(f"release-pr-lock: {exc}",))


@app.command("release-pr-lock")
def release_pr_lock_cmd(
    branch: Annotated[str, _option("--branch", help="The release PR branch (release-please--*).")],
    root: Annotated[Path, _option("--root", help="Repository root.")] = Path(),
) -> None:
    """Run `uv lock` on the release PR branch; commit and push only uv.lock when it changed."""
    outcome = run_release_pr_lock(request=ReleasePrLockRequest(root=root, branch=branch))
    for line in outcome.out:
        typer.echo(line)
    for line in outcome.err:
        typer.echo(line, err=True)
    raise typer.Exit(outcome.rc)


portal_app = typer.Typer(
    no_args_is_help=True, add_completion=False, help="Portal deploy (docker compose + 1Password)."
)
app.add_typer(portal_app, name="portal")

_ENV_FILE = Annotated[
    Path | None,
    _option(
        "--env-file",
        help=f"Host env file with op:// references "
        f"(default: ${ENV_VAR}, else ~/.hermes/hermes-access-portal.env).",
    ),
]
_TOKEN_FILE = Annotated[
    Path | None,
    _option(
        "--op-token-file",
        envvar="HAC_OP_TOKEN_FILE",
        help="File holding `export OP_SERVICE_ACCOUNT_TOKEN=...` (default: caller's environment).",
    ),
]


def _portal_request(env_file: Path | None, token_file: Path | None) -> PortalRequest:
    """Locate the host env file (real home: $HERMES_REAL_HOME, else the passwd db; Hermes overrides HOME)."""
    lookup = EnvFileLookup(
        explicit=env_file,
        env_value=os.environ.get(ENV_VAR) or None,
        real_home=os.environ.get(REAL_HOME_VAR) or None,
        pwd_home=Path(pwd.getpwuid(os.getuid()).pw_dir),
        cwd=Path.cwd(),
        root=REPO_ROOT,
    )
    try:
        choice = locate_env_file(lookup)
    except PortalError as exc:
        typer.echo(f"portal: {exc}", err=True)
        raise typer.Exit(2) from exc
    if choice.warning:
        typer.echo(f"portal: {choice.warning}", err=True)
    return PortalRequest(
        root=REPO_ROOT, base_env=dict(os.environ), env_file=choice.path, op_token_file=token_file
    )


def _finish(outcome: Outcome) -> None:
    for line in outcome.out:
        typer.echo(line)
    for line in outcome.err:
        typer.echo(line, err=True)
    raise typer.Exit(outcome.rc)


@portal_app.command("check")
def portal_check(
    env_file: _ENV_FILE = None,
    resolve: Annotated[bool, _option("--resolve", help="Read each op:// value; print lengths only.")] = False,
    op_token_file: _TOKEN_FILE = None,
) -> None:
    """Check the portal env file (missing/unknown keys, secrets that are not op:// refs)."""
    _finish(
        run_portal_check(_portal_request(env_file, op_token_file), SubprocessPortalRunner(), resolve=resolve)
    )


@portal_app.command("up")
def portal_up(
    env_file: _ENV_FILE = None,
    op_token_file: _TOKEN_FILE = None,
) -> None:
    """Start the portal, resolving op:// references at start."""
    _finish(run_portal_up(_portal_request(env_file, op_token_file), SubprocessPortalRunner()))


@portal_app.command("down")
def portal_down(env_file: _ENV_FILE = None) -> None:
    """Stop the portal."""
    _finish(run_portal_down(_portal_request(env_file, None), SubprocessPortalRunner()))


@portal_app.command("status")
def portal_status(env_file: _ENV_FILE = None) -> None:
    """Show the portal containers."""
    _finish(run_portal_status(_portal_request(env_file, None), SubprocessPortalRunner()))
