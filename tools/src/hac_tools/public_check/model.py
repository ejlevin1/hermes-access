"""Plain data and errors for public-check."""

from dataclasses import dataclass
from enum import StrEnum


class Mode(StrEnum):
    """What to scan."""

    STAGED = "--staged"
    RANGE = "--range"
    ALL = "--all"
    HISTORY = "--history"
    PRE_PUSH = "--pre-push"


class PublicCheckError(Exception):
    """Base of every public-check failure."""


class CommandNotFoundError(PublicCheckError):
    """An external program is not installed."""


class GitError(PublicCheckError):
    """A git command failed."""


class PatternError(PublicCheckError):
    """A pattern or allow regex does not compile."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Request:
    """One public-check invocation."""

    mode: Mode
    revs: str = ""
    stdin: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class CommandResult:
    """Outcome of one external command."""

    rc: int
    stdout: str
    stderr: str


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceLine:
    """One line of content with its location."""

    file: str
    line: int
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Hit:
    """A line that carries system details; never holds the matched text."""

    file: str
    line: int
    pattern: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Result:
    """Final outcome: exit code plus the lines for stdout and stderr."""

    rc: int
    out: tuple[str, ...] = ()
    err: tuple[str, ...] = ()
