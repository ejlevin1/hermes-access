"""release-check: verify the dist/ directory and plugin.yaml before anything is published."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import yaml

TAG_RE = re.compile(r"^v(?P<version>\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?)$")
PUBLISHED = ("hermes_access_client", "hermes_access_admin", "hermes_access_cli")
PLUGIN_REQUIREMENT = "hermes-access-admin"
INTERNAL_PREFIX = "hermes-access-"
_PRE_RANK = {"a": 0, "b": 1, "rc": 2, "": 3}
_VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:(a|b|rc)(\d+))?$")
_CLAUSE_RE = re.compile(r"^(>=|<=|==|!=|>|<)\s*(\S+)$")
_REQ_RE = re.compile(r"^([A-Za-z0-9._-]+)\s*(.*)$")

VersionKey = tuple[int, int, int, int, int]


@dataclass(frozen=True, slots=True, kw_only=True)
class ReleaseRequest:
    """What to check: the tag, the dist directory and the plugin manifest."""

    tag: str
    dist: Path
    plugin_yaml: Path
    version_file: Path | None = None  # release-please `simple` version.txt, checked when it exists


def version_key(text: str) -> VersionKey | None:
    """Order key of a plain `X.Y.Z[aN|bN|rcN]` version (None when it is not one)."""
    match = _VERSION_RE.match(text)
    if match is None:
        return None
    major, minor, patch, kind, number = match.groups()
    return (int(major), int(minor), int(patch), _PRE_RANK[kind or ""], int(number or 0))


def _clause_admits(op: str, bound: VersionKey, version: VersionKey) -> bool:
    return {
        ">=": version >= bound,
        "<=": version <= bound,
        "==": version == bound,
        "!=": version != bound,
        ">": version > bound,
        "<": version < bound,
    }[op]


def specifier_admits(spec: str, version: str) -> bool:
    """True when every comma-separated clause of `spec` admits `version`; unparsable specs admit nothing."""
    key = version_key(version)
    if key is None:
        return False
    for clause in (c.strip() for c in spec.split(",") if c.strip()):
        match = _CLAUSE_RE.match(clause)
        bound = version_key(match.group(2)) if match else None
        if match is None or bound is None or not _clause_admits(match.group(1), bound, key):
            return False
    return True


def _dist_problems(version: str, dist: Path) -> list[str]:
    if not dist.is_dir():
        return [f"dist: {dist} is not a directory"]
    # `uv build` writes dist/.gitignore; dotfiles are never uploaded, so they are not dists.
    names = sorted(p.name for p in dist.iterdir() if not p.name.startswith("."))
    expected: set[str] = set()
    for package in PUBLISHED:
        expected |= {f"{package}-{version}.tar.gz", f"{package}-{version}-py3-none-any.whl"}
    problems = [f"dist: missing {name}" for name in sorted(expected - set(names))]
    problems += [
        f"dist: unexpected file {name} (not one of the published packages at {version})"
        for name in names
        if name not in expected
    ]
    return problems


def _dependency_problems(version: str, deps: list[str]) -> list[str]:
    """Every hermes-access requirement must be an exact `==<tag version>` pin (all packages ship lockstep)."""
    problems: list[str] = []
    names: set[str] = set()
    for dep in deps:
        match = _REQ_RE.match(dep.strip())
        name = match.group(1).lower().replace("_", "-") if match else ""
        if match is None or not name.startswith(INTERNAL_PREFIX):
            continue
        names.add(name)
        if match.group(2).replace(" ", "") != f"=={version}":
            problems.append(f"plugin: python_dependencies {dep!r} is not an exact =={version} pin")
    if PLUGIN_REQUIREMENT not in names:
        problems.append(f"plugin: python_dependencies has no {PLUGIN_REQUIREMENT} requirement")
    return problems


def _plugin_problems(version: str, plugin_yaml: Path) -> list[str]:
    if not plugin_yaml.is_file():
        return [f"plugin: {plugin_yaml} not found"]
    data = yaml.safe_load(plugin_yaml.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return [f"plugin: {plugin_yaml} is not a mapping"]
    problems: list[str] = []
    if str(data.get("version")) != version:
        problems.append(f"plugin: plugin.yaml version {data.get('version')!r} != tag version {version!r}")
    raw = cast("dict[str, object]", data).get("python_dependencies") or []
    deps = [str(d) for d in cast("list[object]", raw)]
    return problems + _dependency_problems(version, deps)


def _version_file_problems(version: str, version_file: Path | None) -> list[str]:
    if version_file is None or not version_file.is_file():
        return []
    text = version_file.read_text(encoding="utf-8").strip()
    if text != version:
        return [f"version file: {version_file} holds {text!r} != tag version {version!r}"]
    return []


def check_release(request: ReleaseRequest) -> list[str]:
    """All problems found (empty list = release is consistent)."""
    match = TAG_RE.match(request.tag)
    if match is None:
        return [f"tag: {request.tag!r} does not match vX.Y.Z[a|b|rc N]"]
    version = match.group("version")
    return (
        _dist_problems(version, request.dist)
        + _plugin_problems(version, request.plugin_yaml)
        + _version_file_problems(version, request.version_file)
    )
