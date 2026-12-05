"""git access through the CommandRunner port."""

import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

from hac_tools.public_check.model import GitError, SourceLine
from hac_tools.public_check.patterns import EXCLUDED
from hac_tools.public_check.ports import CommandRunner

DIFF_FORMAT = (
    "-c",
    "core.quotePath=false",
    "-c",
    "diff.noprefix=false",
    "-c",
    "diff.mnemonicPrefix=false",
)
DIFF_OPTS = ("--no-color", "--no-ext-diff", "--src-prefix=a/", "--dst-prefix=b/")
PATHSPEC = ("--", ".", *(f":!{name}" for name in EXCLUDED))
_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
_GREP = re.compile(r"^(?P<file>.*?):(?P<line>\d+):(?P<text>.*)$")
UNKNOWN_FILE = "<unparsed-file>"
_SHA_PREFIX = re.compile(r"^[0-9a-f]{40,64}:")


def find_root(runner: CommandRunner, cwd: Path) -> Path:
    """Top level of the repo containing `cwd`."""
    done = runner.run(["git", "rev-parse", "--show-toplevel"], cwd=cwd)
    if done.rc != 0:
        msg = "public-check: not inside a git repository"
        raise GitError(msg)
    return Path(done.stdout.strip())


def _header_path(target: str) -> str | None:
    """File of a `+++ ` header; C-quoted names are decoded. None when it cannot be placed."""
    if target.startswith('"') and target.endswith('"') and len(target) > 1:
        try:
            target = target[1:-1].encode("latin-1", "backslashreplace").decode("unicode_escape")
            target = target.encode("latin-1").decode("utf-8", "replace")
        except UnicodeError:
            return None
    return target[2:] if target.startswith("b/") else None


def parse_added_lines(diff: str) -> list[SourceLine]:
    """Every added line of a `-U0` diff as (file, new line number, text)."""
    found: list[SourceLine] = []
    file: str | None = None
    number = 0
    in_hunk = False
    for raw in diff.splitlines():
        if raw.startswith("diff --git "):
            in_hunk, file = False, None
        elif in_hunk and raw.startswith("+"):
            found.append(SourceLine(file=file or UNKNOWN_FILE, line=number, text=raw[1:]))
            number += 1
        elif (hunk := _HUNK.match(raw)) is not None:
            in_hunk, number = True, int(hunk.group(1))
        elif not in_hunk and raw.startswith("+++ "):
            target = raw[4:]
            file = _header_path(target)
    return found


def parse_grep_output(output: str) -> list[SourceLine]:
    """`git grep -n` output (optionally `<sha>:` prefixed), de-duplicated and sorted."""
    unique: set[tuple[str, int, str]] = set()
    for raw in output.splitlines():
        match = _GREP.match(_SHA_PREFIX.sub("", raw))
        if match is not None:
            unique.add((match["file"], int(match["line"]), match["text"]))
    return [SourceLine(file=f, line=n, text=t) for f, n, t in sorted(unique)]


@dataclass(frozen=True, slots=True)
class Git:
    """The few git queries public-check needs."""

    runner: CommandRunner
    root: Path

    def _ok(self, argv: list[str], *, allow_rc1: bool = False) -> str:
        done = self.runner.run(argv, cwd=self.root)
        if done.rc != 0 and not (allow_rc1 and done.rc == 1):
            msg = f"public-check: `{' '.join(argv[:3])}` failed: {done.stderr.strip()[:200]}"
            raise GitError(msg)
        return done.stdout

    def staged_added(self) -> list[SourceLine]:
        """Added lines of the staged diff."""
        argv = ["git", *DIFF_FORMAT, "diff", "--cached", "-U0", *DIFF_OPTS]
        argv += ["--diff-filter=ACMR", *PATHSPEC]
        return parse_added_lines(self._ok(argv))

    def range_added(self, revs: list[str]) -> list[SourceLine]:
        """Added lines of every commit in `revs` (already word-split)."""
        argv = ["git", *DIFF_FORMAT, "log", "-p", "-U0", *DIFF_OPTS, "--format=", *revs, *PATHSPEC]
        return parse_added_lines(self._ok(argv))

    def tree_grep(self, patterns: list[str]) -> list[SourceLine]:
        """One `git grep -E -f` pass over the working tree."""
        return self._grep(patterns, [])

    def history_grep(self, patterns: list[str], baseline: list[str]) -> list[SourceLine]:
        """One `git grep -E -f` pass over every commit not reachable from the baseline."""
        listing = ["git", "rev-list", "--all", *(f"^{sha}" for sha in baseline)]
        commits = self._ok(listing).split()
        return self._grep(patterns, commits) if commits else []

    def _grep(self, patterns: list[str], commits: list[str]) -> list[SourceLine]:
        with tempfile.NamedTemporaryFile("w", suffix=".patterns", encoding="utf-8") as handle:
            handle.write("\n".join(patterns) + "\n")
            handle.flush()
            argv = ["git", "grep", "-n", "-I", "-E", "-f", handle.name, *commits, *PATHSPEC]
            return parse_grep_output(self._ok(argv, allow_rc1=True))
