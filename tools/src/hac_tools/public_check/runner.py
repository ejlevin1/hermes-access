"""Subprocess adapter for the CommandRunner port."""

import subprocess
from collections.abc import Sequence
from pathlib import Path

from hac_tools.public_check.model import CommandNotFoundError, CommandResult


class SubprocessRunner:
    """Runs commands with subprocess (no shell)."""

    def run(self, argv: Sequence[str], *, cwd: Path, stdin: str | None = None) -> CommandResult:
        """Run `argv` in `cwd` and capture its output."""
        try:
            done = subprocess.run(
                list(argv),
                cwd=cwd,
                input=stdin,
                capture_output=True,
                text=True,
                errors="replace",
                check=False,
            )
        except FileNotFoundError as exc:
            msg = f"{argv[0]}: command not found"
            raise CommandNotFoundError(msg) from exc
        return CommandResult(rc=done.returncode, stdout=done.stdout, stderr=done.stderr)
