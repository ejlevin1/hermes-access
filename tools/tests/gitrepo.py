"""Helpers: real temp git repos and the public-check entrypoint."""

import subprocess
from dataclasses import dataclass
from pathlib import Path

from hac_tools.public_check.check import run_public_check
from hac_tools.public_check.model import Mode, Request, Result
from hac_tools.public_check.runner import SubprocessRunner

GIT_ENV = ["-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false"]


@dataclass
class Repo:
    """A temp git repo plus a personal-patterns file."""

    root: Path
    patterns: Path
    home: Path

    def git(self, *args: str) -> str:
        """Run git in the repo and return stdout."""
        done = subprocess.run(
            ["git", *GIT_ENV, *args], cwd=self.root, capture_output=True, text=True, check=True
        )
        return done.stdout.strip()

    def write(self, name: str, text: str) -> None:
        """Write a file (parents created)."""
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8")

    def commit(self, name: str, text: str, message: str = "x") -> str:
        """Write, add, commit; return the new sha."""
        self.write(name, text)
        self.git("add", name)
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def check(self, mode: Mode, *, revs: str = "", stdin: str = "", ci: bool = True) -> Result:
        """Run public-check against this repo."""
        env = {"PUBLIC_CHECK_PATTERNS": str(self.patterns)}
        if ci:
            env["CI"] = "true"
        request = Request(mode=mode, revs=revs, stdin=stdin)
        return run_public_check(
            request, runner=SubprocessRunner(), env=env, account_home=self.home, cwd=self.root
        )


def join(*parts: str) -> str:
    """Build an offending string at runtime so this file never trips the guard."""
    return "".join(parts)
