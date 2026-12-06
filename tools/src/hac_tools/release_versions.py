"""Lockstep versions: every hermes-access package and internal pin is at the release-please manifest version.

All packages ship at ONE version (one release-please root package, one tag). Each package's own version and
every dependency between them is an exact `==<manifest version>` pin carrying `# x-release-please-version`,
and every file holding one is a release-please extra-file, so one release PR bumps them all together.
"""

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import yaml

ANNOTATION = "x-release-please-version"
PLUGIN_YAML = "plugin/plugin.yaml"
UV_LOCK = "uv.lock"
_REQ_RE = re.compile(r"^([A-Za-z0-9._-]+)\s*(.*)$")
_VERSION_LINE_RE = re.compile(r"^\s*version\s*[=:]")

JsonMap = dict[str, object]


class VersionFileError(Exception):
    """A version file that cannot be read or parsed; the message is the problem line."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Member:
    """One workspace package: where its pyproject lives and what it declares."""

    rel: str
    name: str
    version: str | None
    dynamic: tuple[str, ...]
    dependencies: tuple[str, ...]
    text: str


def normalize(name: str) -> str:
    """PEP 503 name normalization."""
    return re.sub(r"[-_.]+", "-", name).lower()


def lockstep_uv_lock_entry(name: str) -> JsonMap:
    """The release-please extra-file that bumps package `name`'s version in uv.lock."""
    return {"type": "toml", "path": UV_LOCK, "jsonpath": f"$.package[?(@.name=='{name}')].version"}


def _read(path: Path, rel: str) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        msg = f"release-config: {rel}: cannot read the file"
        raise VersionFileError(msg) from None


def _toml(text: str, rel: str) -> JsonMap:
    try:
        return cast("JsonMap", tomllib.loads(text))
    except tomllib.TOMLDecodeError:
        msg = f"release-config: {rel}: not valid TOML"
        raise VersionFileError(msg) from None


def _table(value: object) -> JsonMap:
    return cast("JsonMap", value) if isinstance(value, dict) else {}


def _strings(value: object) -> tuple[str, ...]:
    return tuple(str(v) for v in cast("list[object]", value)) if isinstance(value, list) else ()


def workspace_members(root: Path) -> list[Member]:
    """The uv workspace members listed in the root pyproject.toml (sorted by path)."""
    workspace = _table(
        _table(_toml(_read(root / "pyproject.toml", "pyproject.toml"), "pyproject.toml").get("tool"))
    )
    patterns = _strings(_table(_table(workspace.get("uv")).get("workspace")).get("members"))
    dirs = sorted({p.relative_to(root) for pattern in patterns for p in root.glob(pattern)})
    members: list[Member] = []
    for rel_dir in dirs:
        rel = (rel_dir / "pyproject.toml").as_posix()
        if not (root / rel).is_file():
            continue
        text = _read(root / rel, rel)
        project = _table(_toml(text, rel).get("project"))
        version = project.get("version")
        members.append(
            Member(
                rel=rel,
                name=normalize(str(project.get("name", ""))),
                version=None if version is None else str(version),
                dynamic=_strings(project.get("dynamic")),
                dependencies=_strings(project.get("dependencies")),
                text=text,
            )
        )
    return members


def _annotated(text: str, needle: str) -> bool:
    """True when at least one line holds `needle` and every such line carries the annotation."""
    lines = [ln for ln in text.splitlines() if needle in ln]
    return bool(lines) and all(ANNOTATION in ln for ln in lines)


def _pin_problems(rel: str, text: str, deps: tuple[str, ...], internal: set[str], version: str) -> list[str]:
    problems: list[str] = []
    for dep in deps:
        match = _REQ_RE.match(dep.strip())
        if match is None or normalize(match.group(1)) not in internal:
            continue
        if match.group(2).replace(" ", "") != f"=={version}":
            problems.append(f"release-config: {rel}: {dep!r} is not an exact =={version} pin")
        elif not _annotated(text, f'"{dep}"'):
            problems.append(f"release-config: {rel}: the {dep!r} line lacks # {ANNOTATION}")
    return problems


def _member_problems(member: Member, internal: set[str], version: str) -> list[str]:
    rel = member.rel
    problems: list[str] = []
    if "version" in member.dynamic or member.version is None:
        problems.append(
            f'release-config: {rel}: version must be static (`version = "{version}"`), not dynamic'
        )
    elif member.version != version:
        problems.append(f"release-config: {rel}: version {member.version} != manifest version {version}")
    version_lines = [ln for ln in member.text.splitlines() if _VERSION_LINE_RE.match(ln)]
    if member.version is not None and (
        not version_lines or any(ANNOTATION not in ln for ln in version_lines)
    ):
        problems.append(f"release-config: {rel}: the version line lacks # {ANNOTATION}")
    return problems + _pin_problems(rel, member.text, member.dependencies, internal, version)


def _plugin_yaml_problems(root: Path, internal: set[str], version: str) -> list[str]:
    text = _read(root / PLUGIN_YAML, PLUGIN_YAML)
    try:
        data: object = yaml.safe_load(text)
    except yaml.YAMLError:
        return [f"release-config: {PLUGIN_YAML}: not valid YAML"]
    deps = _strings(_table(data).get("python_dependencies"))
    return _pin_problems(PLUGIN_YAML, text, deps, internal, version)


def _uv_lock_problems(root: Path, members: list[Member], version: str) -> list[str]:
    if not (root / UV_LOCK).is_file():
        return []
    packages = _toml(_read(root / UV_LOCK, UV_LOCK), UV_LOCK).get("package")
    locked = {
        normalize(str(_table(p).get("name"))): _table(p).get("version")
        for p in cast("list[object]", packages if isinstance(packages, list) else [])
    }
    return [
        f"release-config: {UV_LOCK}: {m.name} is locked at {locked.get(m.name)} != manifest version {version}"
        for m in members
        if str(locked.get(m.name)) != version
    ]


def _extra_file_problems(extra: list[object], members: list[Member]) -> list[str]:
    rel = "release-please-config.json"
    generic = {str(entry.get("path")) for entry in map(_table, extra) if entry.get("type") == "generic"}
    want_generic = {PLUGIN_YAML, *(m.rel for m in members)}
    problems = [
        f"release-config: {rel}: extra-files lacks {{type: generic, path: {path}}}"
        for path in sorted(want_generic - generic)
    ]
    problems += [
        f"release-config: {rel}: extra-files lacks the uv.lock version entry for {m.name}"
        for m in members
        if lockstep_uv_lock_entry(m.name) not in extra
    ]
    known = [
        *({"type": "generic", "path": p} for p in want_generic),
        *(lockstep_uv_lock_entry(m.name) for m in members),
    ]
    problems += [f"release-config: {rel}: unexpected extra-files entry {e}" for e in extra if e not in known]
    return problems


def lockstep_problems(root: Path, extra_files: list[object], version: str) -> list[str]:
    """Problem lines of the lockstep rule under `root` for the manifest `version` (empty when it holds)."""
    try:
        members = workspace_members(root)
        if not members:
            return ["release-config: pyproject.toml: no uv workspace members found"]
        internal = {m.name for m in members}
        problems = [p for m in members for p in _member_problems(m, internal, version)]
        problems += _plugin_yaml_problems(root, internal, version)
        problems += _uv_lock_problems(root, members, version)
        problems += _extra_file_problems(extra_files, members)
    except VersionFileError as exc:
        return [str(exc)]
    return problems
