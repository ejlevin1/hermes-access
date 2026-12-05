#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml==6.0.3"]
# ///
"""Shell-script policy guard (skill repo-patterns, references/scripting.md).

A shell file is allowed only if it is
  * a thin entrypoint: at most `max_entrypoint_lines` code lines, no function definitions, no control flow
    (if/for/while/until/case/select), and an `exec` line; or
  * listed in `repo-patterns.yaml` under `shell.allow` with a reason (entrypoints that must be thicker,
    container/initdb scripts, approved performance exceptions, legacy files awaiting conversion).

Shell file = extension .sh/.bash/.zsh/.ksh, or a `#!` line whose interpreter is sh/bash/zsh/dash/ksh.

Usage (from the repo root):
  check_shell_policy.py FILE...        check these files (lefthook passes {staged_files})
  check_shell_policy.py --all          check every tracked file (CI)
  check_shell_policy.py --all --baseline   print `shell.allow` YAML for current violations (adoption only)
Exit 0 = clean, 1 = violations, 2 = bad config/usage.
Only dependency is PyYAML (exact pin): after the first run uv serves it from cache, so the hook stays ~0.1 s.
"""

from __future__ import annotations

import argparse
import fnmatch
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

CONFIG_FILE = "repo-patterns.yaml"
DEFAULT_MAX_LINES = 15
SHELL_EXTENSIONS = frozenset({".sh", ".bash", ".zsh", ".ksh"})
SHELL_NAMES = frozenset({"sh", "bash", "zsh", "dash", "ksh"})
FUNC_DEF = re.compile(r"^\s*(function\s+[\w-]+|[\w-]+\s*\(\s*\))\s*\{?")
EXEC_LINE = re.compile(r"^\s*exec\s+\S")
CONTROL_FLOW = re.compile(r"(^|[;&|(\s])(if|for|while|until|case|select)\s")


@dataclass(frozen=True, slots=True, kw_only=True)
class AllowRule:
    path: str
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Policy:
    max_entrypoint_lines: int
    allow: tuple[AllowRule, ...]

    def allowed(self, rel: str) -> bool:
        return any(fnmatch.fnmatchcase(rel, rule.path) for rule in self.allow)


@dataclass(frozen=True, slots=True, kw_only=True)
class Violation:
    path: str
    problem: str


class ConfigError(Exception):
    pass


def load_policy(root: Path) -> Policy:
    cfg = root / CONFIG_FILE
    if not cfg.exists():
        return Policy(max_entrypoint_lines=DEFAULT_MAX_LINES, allow=())
    try:
        data = yaml.safe_load(cfg.read_text()) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"{CONFIG_FILE}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{CONFIG_FILE}: top level must be a mapping with a `shell` mapping")
    shell = data.get("shell") or {}
    if not isinstance(shell, dict):
        raise ConfigError(f"{CONFIG_FILE}: top level must be a mapping with a `shell` mapping")
    allow = shell.get("allow") or []
    if not isinstance(allow, list):
        raise ConfigError(f"{CONFIG_FILE}: shell.allow must be a list")
    rules: list[AllowRule] = []
    for i, raw in enumerate(allow):
        entry = raw if isinstance(raw, dict) else {}
        path, reason = entry.get("path"), entry.get("reason")
        if not isinstance(path, str) or not isinstance(reason, str) or not reason.strip():
            raise ConfigError(f"{CONFIG_FILE}: shell.allow[{i}] needs string `path` and non-empty `reason`")
        rules.append(AllowRule(path=path, reason=reason))
    max_lines = shell.get("max_entrypoint_lines", DEFAULT_MAX_LINES)
    if isinstance(max_lines, bool) or not isinstance(max_lines, int) or max_lines < 1:
        raise ConfigError(f"{CONFIG_FILE}: shell.max_entrypoint_lines must be a positive int")
    return Policy(max_entrypoint_lines=max_lines, allow=tuple(rules))


def is_shell(path: Path) -> bool:
    if path.suffix in SHELL_EXTENSIONS:
        return True
    try:
        with path.open("rb") as fh:
            first = fh.readline(200).decode("utf-8", "replace").strip()
    except OSError:
        return False
    if not first.startswith("#!"):
        return False
    words = first[2:].split()
    if not words:
        return False
    interp = Path(words[0]).name
    if interp == "env":
        rest = [w for w in words[1:] if not w.startswith("-")]
        interp = rest[0] if rest else ""
    return interp in SHELL_NAMES


def code_lines(text: str) -> list[str]:
    return [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]


def thin_problem(path: Path, max_lines: int) -> str | None:
    lines = code_lines(path.read_text(errors="replace"))
    if len(lines) > max_lines:
        return f"{len(lines)} code lines (thin entrypoint max {max_lines})"
    if any(FUNC_DEF.match(ln) for ln in lines):
        return "defines a shell function (logic belongs in Python)"
    if any(CONTROL_FLOW.search(ln) for ln in lines):
        return "has control flow (if/for/while/case); branching logic belongs in Python"
    if not any(EXEC_LINE.match(ln) for ln in lines):
        return "no `exec` line (a thin entrypoint ends by exec-ing uv/the real program)"
    return None


def check(root: Path, rels: list[str], policy: Policy) -> list[Violation]:
    out: list[Violation] = []
    for rel in sorted(set(rels)):
        path = root / rel
        if not path.is_file() or path.is_symlink() or not is_shell(path) or policy.allowed(rel):
            continue
        problem = thin_problem(path, policy.max_entrypoint_lines)
        if problem:
            out.append(Violation(path=rel, problem=problem))
    return out


def tracked_files(root: Path) -> list[str]:
    res = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=True)
    return [p for p in res.stdout.decode().split("\0") if p]


def repo_root() -> Path:
    res = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True)
    return Path(res.stdout.strip())


def to_rel(root: Path, arg: str) -> str:
    p = Path(arg)
    return (p.resolve().relative_to(root) if p.is_absolute() else p).as_posix()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="*")
    ap.add_argument("--all", action="store_true", help="check every tracked file")
    ap.add_argument("--baseline", action="store_true", help="print allow entries for current violations")
    args = ap.parse_args()
    root = repo_root()
    try:
        policy = load_policy(root)
    except ConfigError as exc:
        print(f"shell-policy: {exc}", file=sys.stderr)
        return 2
    rels = tracked_files(root) if args.all else [to_rel(root, f) for f in args.files]
    violations = check(root, rels, policy)
    if args.baseline:
        entries = [{"path": v.path, "reason": "legacy: convert to Python"} for v in violations]
        if entries:
            block = yaml.safe_dump({"allow": entries}, sort_keys=False, width=1000, indent=2)
            print(f"# add to `shell.allow` in {CONFIG_FILE} (keep existing entries):")
            print("".join(f"  {ln}\n" for ln in block.splitlines()), end="")
        return 0
    for v in violations:
        print(f"shell-policy: {v.path}: {v.problem}", file=sys.stderr)
    if violations:
        print(
            "shell-policy: write the logic in Python (uv project + Typer) behind a thin entrypoint, "
            f"or get Eric's OK and add a shell.allow entry with a reason to {CONFIG_FILE}. "
            "See skill repo-patterns, references/scripting.md.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
