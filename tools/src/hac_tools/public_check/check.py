"""Use case: run the secrets layer and the system-info layer for a request."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from hac_tools.public_check.git import Git, find_root
from hac_tools.public_check.gitleaks import scan_secrets
from hac_tools.public_check.model import (
    Hit,
    Mode,
    PatternError,
    PublicCheckError,
    Request,
    Result,
    SourceLine,
)
from hac_tools.public_check.patterns import (
    ALLOW_FILE,
    GENERIC,
    compile_all,
    personal_patterns_path,
    read_baseline,
    read_regex_lines,
)
from hac_tools.public_check.ports import CommandRunner
from hac_tools.public_check.report import build_result
from hac_tools.public_check.scan import find_hits

_ZEROS = re.compile(r"^0+$")


def expand_pre_push(stdin: str) -> list[Request]:
    """Turn git's pre-push stdin lines into range requests (deletes are skipped)."""
    requests: list[Request] = []
    for raw in stdin.splitlines():
        parts = raw.split()
        if len(parts) != 4:  # noqa: PLR2004
            continue
        _, local_sha, _, remote_sha = parts
        if _ZEROS.match(local_sha):
            continue
        revs = f"{local_sha} --not --remotes" if _ZEROS.match(remote_sha) else f"{remote_sha}..{local_sha}"
        requests.append(Request(mode=Mode.RANGE, revs=revs))
    return requests


@dataclass(frozen=True, slots=True, kw_only=True)
class Context:
    """Everything a scan needs, resolved once."""

    git: Git
    patterns: list[tuple[str, re.Pattern[str]]]
    pattern_sources: list[str]
    allow: list[tuple[str, re.Pattern[str]]]


def _candidates(ctx: Context, request: Request) -> list[SourceLine]:
    match request.mode:
        case Mode.STAGED:
            return ctx.git.staged_added()
        case Mode.RANGE:
            return ctx.git.range_added(request.revs.split())
        case Mode.ALL:
            return ctx.git.tree_grep(ctx.pattern_sources)
        case _:
            baseline = read_baseline(ctx.git.root)
            return ctx.git.history_grep(ctx.pattern_sources, baseline)


def _load_context(
    runner: CommandRunner, cwd: Path, env: Mapping[str, str], account_home: Path
) -> tuple[Context, list[str]]:
    root = find_root(runner, cwd)
    notes: list[str] = []
    personal_path = personal_patterns_path(env, account_home)
    if not personal_path.is_file() and not env.get("CI"):
        notes.append(
            f"public-check: note: no personal patterns file at {personal_path}; generic checks only."
        )
    sources = [*GENERIC, *read_regex_lines(personal_path)]
    allow = compile_all(read_regex_lines(root / ALLOW_FILE))
    return Context(
        git=Git(runner, root), patterns=compile_all(sources), pattern_sources=sources, allow=allow
    ), notes


def run_public_check(
    request: Request, *, runner: CommandRunner, env: Mapping[str, str], account_home: Path, cwd: Path
) -> Result:
    """Run both layers; the returned Result carries rc and output (never matched text)."""
    try:
        ctx, notes = _load_context(runner, cwd, env, account_home)
        targets = expand_pre_push(request.stdin) if request.mode is Mode.PRE_PUSH else [request]
        secret_lines: list[str] = []
        hits: list[Hit] = []
        for target in targets:
            rc, lines = scan_secrets(runner, ctx.git.root, target)
            secret_lines += lines if rc else []
            hits += find_hits(_candidates(ctx, target), ctx.patterns, ctx.allow)
    except PatternError as exc:
        return Result(rc=2, err=(str(exc),))
    except PublicCheckError as exc:
        return Result(rc=1, err=(str(exc),))
    return build_result(request.mode, hits, secret_lines, notes)
