#!/usr/bin/env python3
"""devx managed-test wrapper: one call per select mode, over both pytest runs (stdlib only).

The repo's tests are two pytest runs: the root suite (workspace packages, plugin, portal backend) and the
tooling suite under ``tools/`` (its own uv project). Modes: ``--all``, ``--ids KEY...``,
``--packages PATH...`` and ``--match RE``. Case keys ``<suite> > <name>`` come from devx (JUnit classnames
or pytest node-id paths)
and map to node ids of the run they belong to. ``DEVX_TEST_SKIP_IDS`` keys are deselected in their run. A run
with nothing selected is not started; the exit code is the first non-zero run code.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

ROOT_RUN = "root"
TOOLS_RUN = "tools"
RUNS = (ROOT_RUN, TOOLS_RUN)
TOOLS_DIR = "tools"
TOOLS_DEFAULT_PATH = "tools/tests"
JUNIT = "reports/junit.xml"
KEY_SEPARATOR = " > "
MORE_LINE = re.compile(r"^\+\d+ more$")


@dataclass(frozen=True, slots=True)
class NodeRef:
    """A pytest node id located in one of the two runs; ``path`` is relative to the repo root."""

    run: str
    path: str
    rest: str

    @property
    def arg(self) -> str:
        """Command-line argument (cwd = repo root)."""
        return self.path + self.rest

    @property
    def deselect(self) -> str:
        """The node id as the run's rootdir sees it (the tools run's rootdir is ``tools/``)."""
        if self.run == TOOLS_RUN:
            return self.path.removeprefix(TOOLS_DIR + "/") + self.rest
        return self.arg


@dataclass(slots=True)
class Selection:
    """Per-run pytest arguments and deselected ids; ``unmapped`` names keys that map to no run."""

    args: dict[str, list[str]] = field(default_factory=lambda: {run: [] for run in RUNS})
    whole: set[str] = field(default_factory=set)
    deselect: dict[str, list[str]] = field(default_factory=lambda: {run: [] for run in RUNS})
    unmapped: list[str] = field(default_factory=list)


def parse_skip_ids(raw: str) -> list[str]:
    """Quarantined case keys: one per line; blank lines and the ``+N more`` marker are not keys."""
    keys: list[str] = []
    for line in raw.splitlines():
        text = line.strip()
        if text and not MORE_LINE.match(text):
            keys.append(text)
    return keys


def split_key(key: str) -> tuple[str, str] | None:
    """``<suite> > <name>`` split at the first separator; a bare name has no suite (None)."""
    suite, sep, name = key.partition(KEY_SEPARATOR)
    if not sep or not suite or not name:
        return None
    return suite, name


def run_of_path(path: str) -> str:
    """The run a repo-relative test path belongs to."""
    return TOOLS_RUN if path == TOOLS_DIR or path.startswith(TOOLS_DIR + "/") else ROOT_RUN


def locate_file(root: Path, suite: str) -> str | None:
    """Repo-relative path of an existing file for a path-form suite (also as seen from the tools rootdir)."""
    clean = suite.removeprefix("./")
    for candidate in (clean, f"{TOOLS_DIR}/{clean}"):
        if (root / candidate).is_file():
            return candidate
    return None


def locate_classname(root: Path, suite: str) -> tuple[str, list[str]] | None:
    """A JUnit classname (dots; importlib mode): longest prefix that is an existing .py file, rest classes."""
    parts = suite.split(".")
    for cut in range(len(parts), 0, -1):
        found = locate_file(root, "/".join(parts[:cut]) + ".py")
        if found:
            return found, parts[cut:]
    return None


def key_to_node(root: Path, key: str) -> NodeRef | None:
    """Map a case key (either form) to a node id of the right run, or None when it maps to nothing."""
    split = split_key(key)
    if split is None:
        return None
    suite, name = split
    if "/" in suite or suite.endswith(".py"):
        path = locate_file(root, suite)
        classes: list[str] = []
        if path is None:
            return None
    else:
        located = locate_classname(root, suite)
        if located is None:
            return None
        path, classes = located
    rest = "".join(f"::{part}" for part in (*classes, name))
    return NodeRef(run=run_of_path(path), path=path, rest=rest)


def select_ids(root: Path, keys: Sequence[str]) -> Selection:
    """Selection for ``--ids``: each key to the run it belongs to."""
    chosen = Selection()
    for key in keys:
        node = key_to_node(root, key)
        if node is None:
            chosen.unmapped.append(key)
        elif node.arg not in chosen.args[node.run]:
            chosen.args[node.run].append(node.arg)
    return chosen


def select_packages(root: Path, paths: Sequence[str]) -> Selection:
    """Selection for ``--packages``: test paths routed by where they live."""
    chosen = Selection()
    for raw in paths:
        path = raw.removeprefix("./").rstrip("/")
        if (root / path).exists():
            chosen.args[run_of_path(path)].append(path)
        else:
            chosen.unmapped.append(raw)
    return chosen


def select_all() -> Selection:
    """Selection for ``--all``: both runs, their default paths."""
    chosen = Selection()
    chosen.whole.update(RUNS)
    return chosen


def apply_skips(root: Path, chosen: Selection, keys: Sequence[str]) -> None:
    """Add a ``--deselect`` per skipped key to the run it belongs to; unmappable keys are named."""
    for key in keys:
        node = key_to_node(root, key)
        if node is None:
            chosen.unmapped.append(key)
        else:
            chosen.deselect[node.run].append(node.deselect)


def command_for(run: str, args: Sequence[str], deselects: Sequence[str]) -> list[str]:
    """The pytest command of a run (cwd = repo root)."""
    flags = [f"--deselect={item}" for item in deselects]
    if run == TOOLS_RUN:
        return ["uv", "run", "--project", TOOLS_DIR, "pytest", "-q", *flags, *(args or [TOOLS_DEFAULT_PATH])]
    return ["pytest", "-q", "-m", "not perf", f"--junitxml={JUNIT}", *flags, *args]


def env_for(run: str, base: Mapping[str, str]) -> dict[str, str]:
    """Environment of a run: offline uv, and the tools venv for the tools run."""
    env = dict(base)
    env["UV_OFFLINE"] = "1"
    if run == TOOLS_RUN and "HAC_TOOLS_VENV" in base:
        env["UV_PROJECT_ENVIRONMENT"] = base["HAC_TOOLS_VENV"]
    return env


def match_nodes(root: Path, pattern: str, base: Mapping[str, str]) -> Selection:
    """Selection for ``--match``: collect both runs and keep the node ids the RE2 pattern finds."""
    regex = re.compile(pattern)
    chosen = Selection()
    for run in RUNS:
        cmd = command_for(run, [], [])
        cmd = [part for part in cmd if not part.startswith("--junitxml")]
        done = subprocess.run(
            [*cmd, "--collect-only", "-q"],
            cwd=root,
            env=env_for(run, base),
            capture_output=True,
            text=True,
            check=False,
        )
        prefix = TOOLS_DIR + "/" if run == TOOLS_RUN else ""
        for line in done.stdout.splitlines():
            if "::" in line and regex.search(line.strip()):
                chosen.args[run].append(prefix + line.strip())
    return chosen


def execute(root: Path, chosen: Selection, base: Mapping[str, str]) -> int:
    """Run every selected run; the exit code is the first non-zero one. An unselected run is not started."""
    for name in chosen.unmapped:
        sys.stderr.write(f"devx_tests: no node id for {name!r}\n")
    (root / JUNIT).unlink(missing_ok=True)
    code = 0
    for run in RUNS:
        if not chosen.args[run] and run not in chosen.whole:
            continue
        done = subprocess.run(
            command_for(run, chosen.args[run], chosen.deselect[run]),
            cwd=root,
            env=env_for(run, base),
            check=False,
        )
        code = code or done.returncode
    return code


def parser() -> argparse.ArgumentParser:
    """Command line: exactly one mode."""
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_mutually_exclusive_group(required=True)
    modes.add_argument("--all", action="store_true", help="run both suites")
    modes.add_argument("--ids", nargs="*", metavar="KEY", help="case keys '<suite> > <name>'")
    modes.add_argument("--packages", nargs="*", metavar="PATH", help="test paths")
    modes.add_argument("--match", metavar="RE", help="run the collected node ids this pattern finds")
    return cli


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point."""
    opts = parser().parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    base = os.environ
    if opts.all:
        chosen = select_all()
    elif opts.ids is not None:
        chosen = select_ids(root, opts.ids)
    elif opts.packages is not None:
        chosen = select_packages(root, opts.packages)
    else:
        chosen = match_nodes(root, opts.match, base)
    apply_skips(root, chosen, parse_skip_ids(base.get("DEVX_TEST_SKIP_IDS", "")))
    return execute(root, chosen, base)


if __name__ == "__main__":
    sys.exit(main())
