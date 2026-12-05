"""Ports: the only seams to the outside world."""

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from hac_tools.public_check.model import CommandResult


class CommandRunner(Protocol):
    """Run an external command (argv, never a shell string)."""

    def run(self, argv: Sequence[str], *, cwd: Path, stdin: str | None = None) -> CommandResult:
        """Run `argv` in `cwd`; raise CommandNotFoundError when the program is missing."""
        ...
