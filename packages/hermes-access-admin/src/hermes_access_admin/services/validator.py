"""Validation of changes, manifests, policies and snapshot files. The offline functions need no store (the
bundled ``Hermes::`` schema is enough); ``engine`` defaults to the client's ``default_engine()``."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from hermes_access_client.app import default_engine
from hermes_access_client.domain.errors import PolicyCompileError, SnapshotError
from hermes_access_client.domain.hermes_schema import merged_schema
from hermes_access_client.domain.manifest import Manifest
from hermes_access_client.domain.refs import HERMES_NAMESPACE, EntityRef
from hermes_access_client.domain.snapshot import CedarEntity, PolicyText, parse_snapshot_json
from hermes_access_client.ports import PolicyEngine

from hermes_access_admin.domain.reports import StoreState, ValidationIssue, ValidationReport
from hermes_access_admin.services.manifest_tests import (
    resources_named_by_tests,
    run_manifest_tests,
    synthetic_entity,
)
from hermes_access_admin.services.publisher import (
    enabled_policies,
    merged_state_schema,
    snapshot_entities,
)

_NAMESPACE_DECL = re.compile(r"\bnamespace\s+([A-Za-z_][\w:]*)\s*\{")
_TOP_LEVEL_DECL = re.compile(r"^\s*(entity|action|type)\b")
_STRING = re.compile(r'"(?:[^"\\]|\\.)*"')
_NAMESPACE_USE = re.compile(r"(?<![\w:])([A-Za-z_]\w*)::")
_HERMES_UID = re.compile(r'\b(Hermes::(?:User|Group|Role|Profile|Board))::"((?:[^"\\]|\\.)*)"')


def _issue(code: str, message: str, subject: str | None = None) -> ValidationIssue:
    return ValidationIssue(code=code, message=message, subject=subject)


def _problem_issues(problems: Sequence[str]) -> list[ValidationIssue]:
    """Engine messages are ``<policy id>: <detail>`` or ``schema: <detail>``."""
    issues: list[ValidationIssue] = []
    for problem in problems:
        head, _, detail = problem.partition(": ")
        if head == "schema":
            issues.append(_issue("schema", detail))
        else:
            issues.append(_issue("policy", detail or problem, head if detail else None))
    return issues


def validate_policies(
    policies: Sequence[PolicyText], schema: str, *, engine: PolicyEngine | None = None
) -> ValidationReport:
    """Type-check policies against a (merged) schema; one issue per problem naming the policy id."""
    engine = engine or default_engine()
    issues = _problem_issues(engine.validate(policies, schema))
    if not issues:
        try:
            engine.load(policies, schema, ())
        except PolicyCompileError as exc:
            issues.append(_issue("policy-set", str(exc)))
    return ValidationReport(issues=tuple(issues))


def _namespace_issues(manifest: Manifest, registered: Sequence[Manifest]) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    if manifest.namespace == HERMES_NAMESPACE:
        issues.append(
            _issue("namespace", f"namespace {HERMES_NAMESPACE!r} is reserved for Hermes", manifest.app)
        )
    issues.extend(
        _issue(
            "namespace",
            f"namespace {manifest.namespace!r} already belongs to app {other.app!r}",
            manifest.app,
        )
        for other in registered
        if other.app != manifest.app and other.namespace == manifest.namespace
    )
    return issues


def _fragment_issues(manifest: Manifest) -> list[ValidationIssue]:
    text = re.sub(r"//[^\n]*", "", manifest.schema_text)
    issues = [
        _issue(
            "schema",
            f"fragment declares namespace {name!r}, only {manifest.namespace!r} is allowed",
            manifest.app,
        )
        for name in _NAMESPACE_DECL.findall(text)
        if name != manifest.namespace
    ]
    if manifest.namespace not in _NAMESPACE_DECL.findall(text):
        issues.append(
            _issue("schema", f"fragment does not declare namespace {manifest.namespace!r}", manifest.app)
        )
    depth = 0
    for line in text.splitlines():
        if depth == 0 and _TOP_LEVEL_DECL.match(line):
            issues.append(
                _issue(
                    "schema",
                    f"declaration outside namespace {manifest.namespace!r}: {line.strip()}",
                    manifest.app,
                )
            )
        depth += line.count("{") - line.count("}")
    return issues


def _policy_namespace_issues(manifest: Manifest) -> list[ValidationIssue]:
    allowed: set[str] = {HERMES_NAMESPACE, manifest.namespace}
    issues: list[ValidationIssue] = []
    for policy in manifest.default_policies:
        used = set(_NAMESPACE_USE.findall(_STRING.sub('""', policy.text)))
        issues.extend(
            _issue(
                "policy",
                f"mentions namespace {name!r}; only Hermes and {manifest.namespace} are allowed",
                policy.id,
            )
            for name in sorted(used - allowed)
        )
    return issues


def _test_shape_issues(manifest: Manifest) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    seen: set[str] = set()
    for case in manifest.tests:
        if case.name in seen:
            issues.append(_issue("test", "duplicate test name", case.name))
        seen.add(case.name)
    return issues


def _evaluation_issues(
    manifest: Manifest,
    registered: Sequence[Manifest],
    engine: PolicyEngine,
    known: frozenset[EntityRef] | None,
) -> list[ValidationIssue]:
    others = [m for m in registered if m.app != manifest.app]
    manifests = [*others, manifest]
    schema = merged_schema(tuple(m.schema_text for m in manifests))
    policies = [p for m in manifests for p in m.default_policies]
    resources = resources_named_by_tests([manifest])
    issues = [
        ValidationIssue(code="unknown-resource", message=f"{ref} is not in the inventory", severity="warning")
        for ref in resources
        if known is not None and ref not in known
    ]
    entities: list[CedarEntity] = [synthetic_entity(ref) for ref in resources]
    try:
        compiled = engine.load(policies, schema, entities)
    except PolicyCompileError as exc:
        return [*issues, _issue("compile", str(exc), manifest.app)]
    for result in run_manifest_tests(manifest, compiled, engine):
        if not result.passed:
            detail = "; ".join((*result.errors, f"deciding policies: {', '.join(result.reasons) or 'none'}"))
            issues.append(_issue("test", f"expected {result.expect}: {detail}", result.name))
    return issues


def validate_manifest(
    manifest: Manifest,
    registered: Sequence[Manifest] = (),
    *,
    engine: PolicyEngine | None = None,
    known: frozenset[EntityRef] | None = None,
    run_tests: bool = True,
) -> ValidationReport:
    """Validate an app manifest against the Hermes schema and the already ``registered`` manifests.

    ``known`` (profiles/boards of an inventory) turns tests that name other resources into warnings; without
    it nothing is checked against an inventory. ``run_tests=False`` skips evaluating the manifest tests (the
    service runs them against the real store state instead).
    """
    engine = engine or default_engine()
    issues = [
        *_namespace_issues(manifest, registered),
        *_fragment_issues(manifest),
        *_test_shape_issues(manifest),
    ]
    issues.extend(_policy_namespace_issues(manifest))
    others = [m for m in registered if m.app != manifest.app]
    schema = merged_schema(tuple(m.schema_text for m in (*others, manifest)))
    issues.extend(validate_policies(manifest.default_policies, schema, engine=engine).issues)
    if run_tests and not any(i.severity == "error" for i in issues):
        issues.extend(_evaluation_issues(manifest, registered, engine, known))
    return ValidationReport(issues=tuple(issues))


def validate_snapshot(path: Path, *, engine: PolicyEngine | None = None) -> ValidationReport:
    """Parse a snapshot file as v1 and compile it (schema, policies, entities)."""
    engine = engine or default_engine()
    try:
        snapshot = parse_snapshot_json(path.read_bytes())
    except OSError as exc:
        return ValidationReport(issues=(_issue("snapshot", f"cannot read {path}: {exc}"),))
    except SnapshotError as exc:
        return ValidationReport(issues=(_issue("snapshot", str(exc)),))
    issues = _problem_issues(engine.validate(snapshot.policies, snapshot.schema_text))
    try:
        engine.load(
            snapshot.policies, snapshot.schema_text, snapshot.entities, generation=snapshot.generation
        )
    except PolicyCompileError as exc:
        issues.append(_issue("compile", str(exc)))
    return ValidationReport(issues=tuple(issues))


def validate_state(state: StoreState, *, engine: PolicyEngine) -> ValidationReport:
    """Everything a publish would need: policies type-check against the merged schema, entities fit it, and
    policies naming unknown entities are warned about."""
    policies, schema = enabled_policies(state), merged_state_schema(state)
    issues = _problem_issues(engine.validate(policies, schema))
    try:
        engine.load(policies, schema, snapshot_entities(state))
    except PolicyCompileError as exc:
        issues.append(_issue("compile", str(exc)))
    issues.extend(_dangling_references(state))
    return ValidationReport(issues=tuple(issues))


def _dangling_references(state: StoreState) -> list[ValidationIssue]:
    existing = {e.ref for e in state.entities}
    issues: list[ValidationIssue] = []
    for policy in state.policies:
        if not policy.enabled:
            continue
        for type_, id_ in _HERMES_UID.findall(policy.text):
            ref = EntityRef(type_, id_)
            if ref not in existing:
                issues.append(
                    ValidationIssue(
                        code="unknown-entity",
                        message=f"references unknown {ref}",
                        subject=policy.id,
                        severity="warning",
                    )
                )
    return issues


@dataclass(frozen=True, slots=True)
class OfflineValidator:
    """The offline validators bound to one engine (built by ``app.build_offline_validator``)."""

    engine: PolicyEngine

    def manifest(self, manifest: Manifest, registered: Sequence[Manifest] = ()) -> ValidationReport:
        """``validate_manifest`` with this engine."""
        return validate_manifest(manifest, registered, engine=self.engine)

    def policies(self, policies: Sequence[PolicyText], schema: str) -> ValidationReport:
        """``validate_policies`` with this engine."""
        return validate_policies(policies, schema, engine=self.engine)

    def snapshot(self, path: Path) -> ValidationReport:
        """``validate_snapshot`` with this engine."""
        return validate_snapshot(path, engine=self.engine)
