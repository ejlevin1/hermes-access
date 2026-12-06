"""release-config-check: prove the release-please wiring from the repo files (no network, no git)."""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import yaml

SHA_RE = re.compile(r"^[^@\s]+@[0-9a-f]{40}$")
ANNOTATION = "x-release-please-version"
ADMIN = "hermes-access-admin"
PUBLISH_ENVIRONMENTS = {
    "publish-client": "pypi",
    "publish-admin": "pypi-admin",
    "publish-cli": "pypi-cli",
}
_PIN_RE = re.compile(rf"^{ADMIN}==(?P<version>\S+)$")
_DISPATCH_RE = re.compile(r"\bgh\s+workflow\s+run\s+release\.yml\b")

JsonMap = dict[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class ReleaseConfigRequest:
    """Where the repo lives."""

    root: Path


@dataclass(frozen=True, slots=True, kw_only=True)
class JobFacts:
    """What the checks need of one workflow job."""

    name: str
    environment: str | None
    permissions: dict[str, str]
    runs: tuple[str, ...]
    condition: str


@dataclass(frozen=True, slots=True, kw_only=True)
class WorkflowFacts:
    """A parsed workflow: its jobs and every `uses:` reference."""

    jobs: dict[str, JobFacts]
    uses: tuple[str, ...]


class _Problem(Exception):  # noqa: N818 - a one-line report, not an error condition
    """A file that cannot be read or parsed; the message is the problem line."""


def _mapping(value: object) -> JsonMap:
    return cast("JsonMap", value) if isinstance(value, dict) else {}


def _read(path: Path, rel: str) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        msg = f"release-config: {rel}: cannot read the file"
        raise _Problem(msg) from None


def _load_json(root: Path, rel: str) -> JsonMap:
    try:
        data: object = json.loads(_read(root / rel, rel))
    except ValueError:
        msg = f"release-config: {rel}: not valid JSON"
        raise _Problem(msg) from None
    if not isinstance(data, dict):
        msg = f"release-config: {rel}: expected a JSON object"
        raise _Problem(msg)
    return cast("JsonMap", data)


def _load_yaml(text: str, rel: str) -> JsonMap:
    try:
        data: object = yaml.safe_load(text)
    except yaml.YAMLError:
        msg = f"release-config: {rel}: not valid YAML"
        raise _Problem(msg) from None
    if not isinstance(data, dict):
        msg = f"release-config: {rel}: expected a YAML mapping"
        raise _Problem(msg)
    return cast("JsonMap", data)


def _str_map(value: object) -> dict[str, str]:
    return {str(k): str(v) for k, v in _mapping(value).items()}


def _job_facts(name: str, raw: object) -> JobFacts:
    job = _mapping(raw)
    env = job.get("environment")
    env_name = env if isinstance(env, str) else cast("str | None", _mapping(env).get("name"))
    steps = job.get("steps")
    step_list = cast("list[object]", steps) if isinstance(steps, list) else []
    runs = tuple(str(_mapping(s)["run"]) for s in step_list if "run" in _mapping(s))
    return JobFacts(
        name=name,
        environment=env_name,
        permissions=_str_map(job.get("permissions")),
        runs=runs,
        condition=str(job.get("if", "")),
    )


def _uses_of(raw: object) -> list[str]:
    if isinstance(raw, dict):
        found = [str(v) for k, v in cast("JsonMap", raw).items() if k == "uses" and isinstance(v, str)]
        return found + [u for v in cast("JsonMap", raw).values() for u in _uses_of(v)]
    if isinstance(raw, list):
        return [u for v in cast("list[object]", raw) for u in _uses_of(v)]
    return []


def parse_workflow(text: str, rel: str) -> WorkflowFacts:
    """Parse one workflow file into the facts the rules check."""
    data = _load_yaml(text, rel)
    jobs = {name: _job_facts(name, raw) for name, raw in _mapping(data.get("jobs")).items()}
    return WorkflowFacts(jobs=jobs, uses=tuple(_uses_of(data)))


def _plugin_problems(root: Path, manifest_version: str) -> list[str]:
    rel = "plugin/plugin.yaml"
    text = _read(root / rel, rel)
    data = _load_yaml(text, rel)
    problems: list[str] = []
    if str(data.get("version")) != manifest_version:
        problems.append(
            f"release-config: {rel}: version {data.get('version')} != manifest version {manifest_version}"
        )
    deps = data.get("python_dependencies")
    dep_list = [str(d) for d in cast("list[object]", deps)] if isinstance(deps, list) else []
    admin = [d for d in dep_list if d.startswith(ADMIN)]
    if len(admin) != 1:
        return [*problems, f"release-config: {rel}: expected exactly one {ADMIN} requirement"]
    match = _PIN_RE.match(admin[0].replace(" ", ""))
    if match is None or match.group("version") != manifest_version:
        problems.append(f"release-config: {rel}: {admin[0]} must be pinned to {ADMIN}=={manifest_version}")
    lines = text.splitlines()
    for needle in ("version:", f'- "{ADMIN}', f"- '{ADMIN}", f"- {ADMIN}"):
        hits = [ln for ln in lines if ln.lstrip().startswith(needle)]
        if hits and all(ANNOTATION not in ln for ln in hits):
            problems.append(f"release-config: {rel}: line `{hits[0].strip()}` lacks # {ANNOTATION}")
    return problems


def _config_problems(config: JsonMap) -> list[str]:
    rel = "release-please-config.json"
    problems: list[str] = []
    packages = _mapping(config.get("packages"))
    if list(packages) != ["."]:
        problems.append(f'release-config: {rel}: packages must be exactly ["."], found {sorted(packages)}')
    root_pkg = _mapping(packages.get("."))
    if root_pkg.get("include-component-in-tag") is not False:
        problems.append(f"release-config: {rel}: include-component-in-tag must be false")
    if root_pkg.get("include-v-in-tag") is not True:
        problems.append(f"release-config: {rel}: include-v-in-tag must be true")
    extra = cast("list[object]", root_pkg.get("extra-files") or [])
    paths = [_mapping(e).get("path", e) for e in extra]
    if paths != ["plugin/plugin.yaml"]:
        problems.append(f"release-config: {rel}: extra-files must be exactly plugin/plugin.yaml")
    return problems


def _please_problems(facts: WorkflowFacts, rel: str) -> list[str]:
    publish = facts.jobs.get("publish")
    if publish is None:
        return [f"release-config: {rel}: no `publish` job dispatching release.yml"]
    problems: list[str] = []
    if not any(_DISPATCH_RE.search(run) for run in publish.runs):
        problems.append(f"release-config: {rel}: publish job does not run `gh workflow run release.yml`")
    if "release_created" not in publish.condition:
        problems.append(f"release-config: {rel}: publish job is not conditioned on release_created")
    if publish.permissions.get("actions") != "write":
        problems.append(f"release-config: {rel}: publish job needs `permissions: actions: write`")
    return problems


def _release_problems(facts: WorkflowFacts, rel: str) -> list[str]:
    problems: list[str] = []
    for name, environment in PUBLISH_ENVIRONMENTS.items():
        job = facts.jobs.get(name)
        if job is None:
            problems.append(f"release-config: {rel}: missing job {name}")
            continue
        if job.environment != environment:
            problems.append(
                f"release-config: {rel}: {name} environment is {job.environment}, want {environment}"
            )
        if job.permissions != {"id-token": "write"}:
            problems.append(
                f"release-config: {rel}: {name} permissions must be exactly id-token: write, "
                f"found {job.permissions}"
            )
    return problems


def _uses_problems(facts: WorkflowFacts, rel: str) -> list[str]:
    return [
        f"release-config: {rel}: `uses: {u}` is not pinned to a 40-hex SHA"
        for u in facts.uses
        if not u.startswith("./") and not SHA_RE.match(u)
    ]


def _workflow_problems(root: Path, manifest_version: str) -> list[str]:
    del manifest_version
    wf_dir = root / ".github" / "workflows"
    problems: list[str] = []
    for path in sorted(wf_dir.glob("*.y*ml")):
        rel = f".github/workflows/{path.name}"
        facts = parse_workflow(_read(path, rel), rel)
        problems += _uses_problems(facts, rel)
        if path.name == "release-please.yml":
            problems += _please_problems(facts, rel)
        if path.name == "release.yml":
            problems += _release_problems(facts, rel)
    for needed in ("release.yml", "release-please.yml"):
        if not (wf_dir / needed).is_file():
            problems.append(f"release-config: .github/workflows/{needed}: missing")
    return problems


def check_release_config(request: ReleaseConfigRequest) -> list[str]:
    """Problem lines of the release-please wiring under `request.root` (empty when it holds)."""
    root = request.root
    try:
        manifest = _load_json(root, ".release-please-manifest.json")
        config = _load_json(root, "release-please-config.json")
        version = str(manifest.get(".", ""))
        problems = (
            []
            if re.match(r"^\d+\.\d+\.\d+$", version)
            else ["release-config: .release-please-manifest.json: needs a `.` entry with X.Y.Z"]
        )
        if list(manifest) != ["."]:
            problems.append("release-config: .release-please-manifest.json: must hold only the `.` package")
        problems += _config_problems(config)
        problems += _plugin_problems(root, version)
        problems += _workflow_problems(root, version)
    except _Problem as exc:
        return [str(exc)]
    return problems
