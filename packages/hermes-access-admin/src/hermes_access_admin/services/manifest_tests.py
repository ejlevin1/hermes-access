"""Runs an app manifest's policy tests against a compiled policy set."""

from __future__ import annotations

from collections.abc import Sequence

from hermes_access_client.domain.decision import CONTEXT_APP, CONTEXT_CLIENT, Request
from hermes_access_client.domain.engine import CompiledPolicies
from hermes_access_client.domain.errors import HermesAccessError
from hermes_access_client.domain.manifest import Manifest, PolicyTestCase
from hermes_access_client.domain.refs import BOARD_TYPE, PROFILE_TYPE, ActionRef, EntityRef
from hermes_access_client.domain.snapshot import CedarEntity
from hermes_access_client.ports import PolicyEngine

from hermes_access_admin.domain.reports import PolicyTestResult, StoreState
from hermes_access_admin.services.publisher import (
    enabled_policies,
    merged_state_schema,
    snapshot_entities,
    stored_manifest,
)
from hermes_access_admin.services.state_ops import default_attrs

DEFAULT_TEST_CLIENT = "test"


def request_of(app: str, case: PolicyTestCase) -> Request:
    """The ``Request`` a manifest test stands for; raises ``HermesAccessError`` for a malformed uid."""
    context = {CONTEXT_CLIENT: DEFAULT_TEST_CLIENT, CONTEXT_APP: app, **case.context}
    return Request(
        principal=case.principal,
        groups=None if case.groups is None else frozenset(case.groups),
        action=ActionRef.parse(case.action),
        resource=EntityRef.parse(case.resource),
        context=context,
    )


def resources_named_by_tests(manifests: Sequence[Manifest]) -> tuple[EntityRef, ...]:
    """Every Hermes profile/board the tests of ``manifests`` name as resource (unparsable ones skipped)."""
    refs: dict[EntityRef, None] = {}
    for manifest in manifests:
        for case in manifest.tests:
            try:
                ref = EntityRef.parse(case.resource)
            except HermesAccessError:
                continue
            if ref.type in (PROFILE_TYPE, BOARD_TYPE):
                refs[ref] = None
    return tuple(refs)


def synthetic_entity(ref: EntityRef) -> CedarEntity:
    """A stand-in entity (schema-default attributes) for a test resource the world does not have."""
    return CedarEntity.model_validate(
        {"uid": {"type": ref.type, "id": ref.id}, "attrs": default_attrs(ref), "parents": []}
    )


def run_manifest_tests(
    manifest: Manifest, compiled: CompiledPolicies, engine: PolicyEngine
) -> tuple[PolicyTestResult, ...]:
    """Decide every test of ``manifest`` and compare with its expectation."""
    results: list[PolicyTestResult] = []
    for case in manifest.tests:
        try:
            request = request_of(manifest.app, case)
        except HermesAccessError as exc:
            results.append(_result(manifest.app, case, passed=False, errors=(str(exc),)))
            continue
        decision = engine.decide(compiled, [request])[0]
        passed = decision.allow == (case.expect == "allow") and not decision.errors
        results.append(
            _result(manifest.app, case, passed=passed, reasons=decision.reasons, errors=decision.errors)
        )
    return tuple(results)


def _result(
    app: str,
    case: PolicyTestCase,
    *,
    passed: bool,
    reasons: tuple[str, ...] = (),
    errors: tuple[str, ...] = (),
) -> PolicyTestResult:
    return PolicyTestResult(
        app=app, name=case.name, expect=case.expect, passed=passed, reasons=reasons, errors=errors
    )


def run_state_tests(
    state: StoreState, engine: PolicyEngine, *, policy_id: str | None = None
) -> tuple[PolicyTestResult, ...]:
    """Run the tests of every app registered in ``state`` against ``state``'s published policy set.

    Resources the state does not know get stand-in entities. With ``policy_id`` only tests whose decision that
    policy takes part in are returned.
    """
    manifests = [stored_manifest(a) for a in state.apps]
    entities = list(snapshot_entities(state))
    known = {e.uid.ref() for e in entities}
    entities.extend(synthetic_entity(r) for r in resources_named_by_tests(manifests) if r not in known)
    compiled = engine.load(
        enabled_policies(state), merged_state_schema(state), entities, generation=state.generation
    )
    results = [r for m in manifests for r in run_manifest_tests(m, compiled, engine)]
    if policy_id is not None:
        results = [r for r in results if policy_id in r.reasons]
    return tuple(results)
