"""release-pr-lock: re-lock uv.lock on the release-please PR branch and push it when the versions moved.

release-please bumps every package version and internal `==` pin (generic extra-files) but cannot regenerate
uv.lock: its `toml` extra-file updater left the v0.1.4 release PR's lock at 0.1.3 (`uv sync --locked` failed).
The `release-pr-lock` job in release-please.yml runs this on the PR branch after release-please writes it.
"""

from dataclasses import dataclass
from pathlib import Path

from hac_tools.public_check.model import CommandResult
from hac_tools.public_check.ports import CommandRunner

UV_LOCK = "uv.lock"
BRANCH_PREFIX = "release-please--"
COMMIT_MESSAGE = "chore(release): sync uv.lock with the release versions"
BOT_IDENTITY = (
    "-c",
    "user.name=github-actions[bot]",
    "-c",
    "user.email=41898282+github-actions[bot]@users.noreply.github.com",
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ReleasePrLockRequest:
    """The checked-out release PR branch to re-lock and push to."""

    root: Path
    branch: str
    remote: str = "origin"


@dataclass(frozen=True, slots=True, kw_only=True)
class LockOutcome:
    """Exit code plus the lines to print (stdout, stderr)."""

    rc: int
    out: tuple[str, ...] = ()
    err: tuple[str, ...] = ()


USAGE_RC = 2

Step = tuple[str, list[str]]


def _run_steps(
    runner: CommandRunner, root: Path, steps: list[Step]
) -> tuple[LockOutcome | None, CommandResult]:
    """Run `steps` in order; stop at the first failure (returned as an outcome) or return the last result."""
    result = CommandResult(rc=0, stdout="", stderr="")
    for name, argv in steps:
        result = runner.run(argv, cwd=root)
        if result.rc != 0:
            detail = (result.stderr or result.stdout).strip().splitlines()
            return LockOutcome(
                rc=1, err=(f"release-pr-lock: {name} failed (exit {result.rc})", *detail)
            ), result
    return None, result


def release_pr_lock(request: ReleasePrLockRequest, runner: CommandRunner) -> LockOutcome:
    """Run `uv lock`; when uv.lock changed, commit only uv.lock and push it to the release PR branch."""
    branch = request.branch
    if not branch.startswith(BRANCH_PREFIX):
        return LockOutcome(
            rc=USAGE_RC,
            err=(f"release-pr-lock: {branch!r} is not a release-please branch ({BRANCH_PREFIX}*)",),
        )
    failure, status = _run_steps(
        runner,
        request.root,
        [("uv lock", ["uv", "lock"]), ("git status", ["git", "status", "--porcelain", "--", UV_LOCK])],
    )
    if failure is not None:
        return failure
    if not status.stdout.strip():
        return LockOutcome(rc=0, out=(f"release-pr-lock: {UV_LOCK} already current on {branch}",))
    failure, _ = _run_steps(
        runner,
        request.root,
        [
            ("git commit", ["git", *BOT_IDENTITY, "commit", "-m", COMMIT_MESSAGE, "--", UV_LOCK]),
            ("git push", ["git", "push", request.remote, f"HEAD:refs/heads/{branch}"]),
        ],
    )
    return failure or LockOutcome(rc=0, out=(f"release-pr-lock: pushed {UV_LOCK} to {branch}",))
