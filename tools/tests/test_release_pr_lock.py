"""release-pr-lock: re-lock the release PR branch and push only uv.lock when it changed."""

import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from gitrepo import GIT_ENV, Repo
from hac_tools.cli import app
from hac_tools.public_check.model import CommandResult
from hac_tools.public_check.runner import SubprocessRunner
from hac_tools.release_pr_lock import COMMIT_MESSAGE, USAGE_RC, ReleasePrLockRequest, release_pr_lock
from typer.testing import CliRunner

BRANCH = "release-please--branches--main"
OK = CommandResult(rc=0, stdout="", stderr="")


@dataclass
class FakeRunner:
    """Answers each argv prefix with a canned result and records every call."""

    answers: dict[tuple[str, ...], CommandResult] = field(
        default_factory=dict[tuple[str, ...], CommandResult]
    )
    calls: list[tuple[str, ...]] = field(default_factory=list[tuple[str, ...]])

    def run(self, argv: Sequence[str], *, cwd: Path, stdin: str | None = None) -> CommandResult:
        del cwd, stdin
        self.calls.append(tuple(argv))
        for prefix, result in self.answers.items():
            if tuple(argv[: len(prefix)]) == prefix:
                return result
        return OK


def changed() -> dict[tuple[str, ...], CommandResult]:
    return {("git", "status"): CommandResult(rc=0, stdout=" M uv.lock\n", stderr="")}


def request(root: Path = Path(), branch: str = BRANCH) -> ReleasePrLockRequest:
    return ReleasePrLockRequest(root=root, branch=branch)


def test_unchanged_lock_commits_and_pushes_nothing() -> None:
    runner = FakeRunner()
    outcome = release_pr_lock(request(), runner)
    assert outcome.rc == 0
    assert outcome.out == (f"release-pr-lock: uv.lock already current on {BRANCH}",)
    assert [c[:2] for c in runner.calls] == [("uv", "lock"), ("git", "status")]


def test_changed_lock_commits_only_uv_lock_and_pushes_to_the_branch() -> None:
    runner = FakeRunner(answers=changed())
    outcome = release_pr_lock(request(), runner)
    assert outcome.rc == 0
    assert outcome.out == (f"release-pr-lock: pushed uv.lock to {BRANCH}",)
    commit = next(c for c in runner.calls if "commit" in c)
    assert commit[-2:] == ("--", "uv.lock")
    assert "--no-verify" not in commit
    assert runner.calls[-1] == ("git", "push", "origin", f"HEAD:refs/heads/{BRANCH}")


@pytest.mark.parametrize("branch", ["main", "feature/x", ""])
def test_refuses_a_branch_release_please_does_not_own(branch: str) -> None:
    runner = FakeRunner()
    outcome = release_pr_lock(request(branch=branch), runner)
    assert outcome.rc == USAGE_RC
    assert "is not a release-please branch" in outcome.err[0]
    assert runner.calls == []


@pytest.mark.parametrize(
    ("prefix", "step"),
    [
        (("uv", "lock"), "uv lock"),
        (("git", "status"), "git status"),
        (("git", "-c"), "git commit"),
        (("git", "push"), "git push"),
    ],
)
def test_a_failing_step_stops_with_its_output(prefix: tuple[str, ...], step: str) -> None:
    answers = changed()
    answers[prefix] = CommandResult(rc=3, stdout="", stderr="boom\n")
    runner = FakeRunner(answers=answers)
    outcome = release_pr_lock(request(), runner)
    assert outcome.rc == 1
    assert outcome.err == (f"release-pr-lock: {step} failed (exit 3)", "boom")
    assert runner.calls[-1][: len(prefix)] == prefix


def test_cli_refuses_main() -> None:
    result = CliRunner().invoke(app, ["release-pr-lock", "--branch", "main"])
    assert result.exit_code == USAGE_RC
    assert "is not a release-please branch" in result.output


# Adapter: real git against a bare remote; only `uv lock` is simulated (it would need the real workspace).


@dataclass
class LockingRunner:
    """Real subprocesses, except `uv lock`, which applies `relock` to the checkout instead."""

    relock: Callable[[Path], None]
    inner: SubprocessRunner = field(default_factory=SubprocessRunner)

    def run(self, argv: Sequence[str], *, cwd: Path, stdin: str | None = None) -> CommandResult:
        if list(argv) == ["uv", "lock"]:
            self.relock(cwd)
            return OK
        return self.inner.run(argv, cwd=cwd, stdin=stdin)


def git(cwd: Path, *args: str) -> str:
    done = subprocess.run(["git", *GIT_ENV, *args], cwd=cwd, capture_output=True, text=True, check=True)
    return done.stdout.strip()


@pytest.fixture
def pr_checkout(repo: Repo, tmp_path: Path) -> Repo:
    """`repo` on the release PR branch, tracking a bare `origin` that holds the branch."""
    repo.commit("uv.lock", 'version = "0.1.3"', "lock")
    remote = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    repo.git("remote", "add", "origin", str(remote))
    repo.git("checkout", "-q", "-b", BRANCH)
    repo.git("push", "-q", "origin", BRANCH)
    return repo


@pytest.mark.adapter
def test_pushes_only_uv_lock_to_the_remote_branch(pr_checkout: Repo, tmp_path: Path) -> None:
    pr_checkout.write("stray.txt", "not mine")
    pr_checkout.write("README.md", "edited but not mine")

    def relock(root: Path) -> None:
        (root / "uv.lock").write_text('version = "0.1.4"\n')

    outcome = release_pr_lock(request(pr_checkout.root), LockingRunner(relock=relock))
    assert outcome.rc == 0, outcome.err
    remote = tmp_path / "origin.git"
    assert git(remote, "log", "-1", "--format=%s", BRANCH) == COMMIT_MESSAGE
    assert git(remote, "diff", "--name-only", f"{BRANCH}~1", BRANCH) == "uv.lock"
    assert git(remote, "show", f"{BRANCH}:uv.lock") == 'version = "0.1.4"'
    assert git(remote, "log", "-1", "--format=%an", BRANCH) == "github-actions[bot]"


@pytest.mark.adapter
def test_unchanged_lock_leaves_the_remote_alone(pr_checkout: Repo, tmp_path: Path) -> None:
    before = git(tmp_path / "origin.git", "rev-parse", BRANCH)
    outcome = release_pr_lock(request(pr_checkout.root), LockingRunner(relock=lambda _root: None))
    assert outcome.rc == 0
    assert git(tmp_path / "origin.git", "rev-parse", BRANCH) == before
