"""``CedarEngine``: the real ``PolicyEngine`` over cedarpy (client and admin both decide through it).

Per ``load`` the schema, the policy set, the non-user entities and the full entity set are parsed once. When a
request's groups are already among the principal's stored group parents (and it brings no extra entities) the
precompiled full set decides. Otherwise the engine adds the smallest slice per request: the ``Hermes::User``
entity with its stored parents plus the request's verified groups (``groups=None`` = UNKNOWN: no group parents
at all) and the app's extra entities. Requests that share the same delta are batch-decided together.
Cedar names policies by position (``policyN``); the engine maps those back to the stored ids, so
``Decision.reasons`` are stored policy ids.
"""

# cedarpy annotates some parameters as bare ``dict``; the unknowns stop at this adapter.
# pyright: reportUnknownMemberType=false

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import cast

import cedarpy

from hermes_access_client.domain.decision import Decision, Request
from hermes_access_client.domain.engine import CompiledPolicies
from hermes_access_client.domain.errors import PolicyCompileError
from hermes_access_client.domain.ids import user_id
from hermes_access_client.domain.refs import GROUP_TYPE, USER_TYPE, Entity, EntityRef
from hermes_access_client.domain.snapshot import CedarEntity, PolicyText

log = logging.getLogger(__name__)

_CORE_TYPES = frozenset({"Hermes::Role", GROUP_TYPE})
"""Entity types every slice needs (the principal's ancestors); resources are added per request."""

_DeltaKey = tuple[str, frozenset[str] | None, str, bool]
"""(principal id, groups or None, JSON of the extra entities, precompiled): requests sharing it share one
batch. ``precompiled`` means the stored entities already hold the request's group parents."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _CedarHandle:
    schema: cedarpy.Schema
    policy_set: cedarpy.PolicySet
    base: cedarpy.Entities
    core: cedarpy.Entities
    resources: dict[tuple[str, str], dict[str, object]]
    full: cedarpy.Entities
    users: dict[str, CedarEntity]
    user_json: dict[str, dict[str, object]]
    user_groups: dict[str, frozenset[str]]
    id_by_position: dict[str, str]


def _uid_json(ref: EntityRef) -> dict[str, str]:
    return {"type": ref.type, "id": ref.id}


def _entity_json(entity: Entity) -> dict[str, object]:
    return {
        "uid": _uid_json(entity.ref),
        "attrs": dict(entity.attrs),
        "parents": [_uid_json(p) for p in entity.parents],
    }


def _check_single_statements(policies: Sequence[PolicyText]) -> None:
    seen: set[str] = set()
    for policy in policies:
        if policy.id in seen:
            raise PolicyCompileError(f"duplicate policy id {policy.id!r}")
        seen.add(policy.id)
        try:
            count = len(cedarpy.PolicySet.from_str(policy.text))
        except ValueError as exc:
            raise PolicyCompileError(f"policy {policy.id!r} does not parse: {exc}") from exc
        if count != 1:
            raise PolicyCompileError(f"policy {policy.id!r} must hold exactly one statement, found {count}")


def _user_json(handle: _CedarHandle, principal: str, groups: frozenset[str] | None) -> dict[str, object]:
    """The user entity for one request: stored facts, parents = non-group parents + the allowed groups."""
    stored: dict[str, object] | None = handle.user_json.get(principal)
    if stored is None:
        uid = {"type": USER_TYPE, "id": principal}
        stored = {"uid": uid, "attrs": {"email": principal, "attrs": []}, "parents": []}
    parents = [p for p in cast("list[dict[str, str]]", stored["parents"]) if p["type"] != GROUP_TYPE]
    if groups is not None:
        stored_groups = handle.user_groups.get(principal, frozenset())
        wanted = sorted(stored_groups | groups)
        parents.extend({"type": GROUP_TYPE, "id": g} for g in wanted)
    return {**stored, "parents": parents}


def _extras_key(req: Request) -> str:
    if not req.extra_entities:  # the common case: no JSON work at all
        return "[]"
    return json.dumps([_entity_json(e) for e in req.extra_entities], sort_keys=True)


def _deny_all(count: int, error: str, generation: int) -> list[Decision]:
    return [Decision(allow=False, errors=(error,), generation=generation) for _ in range(count)]


class CedarEngine:
    """``PolicyEngine`` backed by cedarpy 4.12 (precompiled ``PolicySet``/``Entities``/``Schema``)."""

    def load(
        self,
        policies: Sequence[PolicyText],
        schema: str,
        entities: Sequence[CedarEntity],
        *,
        generation: int = 0,
    ) -> CompiledPolicies:
        """Compile one generation; raises ``PolicyCompileError`` on any parse or entity-validation error."""
        _check_single_statements(policies)
        users = {e.uid.id: e for e in entities if e.uid.type == USER_TYPE}
        others = [e.model_dump(mode="json") for e in entities if e.uid.type != USER_TYPE]
        try:
            parsed_schema = cedarpy.Schema.from_str(schema)
            policy_set = cedarpy.PolicySet.from_str("\n".join(p.text for p in policies))
            base = cedarpy.Entities.from_json_str(json.dumps(others), parsed_schema)
            everything = [e.model_dump(mode="json") for e in entities]
            full = cedarpy.Entities.from_json_str(json.dumps(everything), parsed_schema)
            core_json = [e.model_dump(mode="json") for e in entities if e.uid.type in _CORE_TYPES]
            core = cedarpy.Entities.from_json_str(json.dumps(core_json), parsed_schema)
        except ValueError as exc:
            raise PolicyCompileError(f"generation {generation} does not compile: {exc}") from exc
        handle = _CedarHandle(
            schema=parsed_schema,
            policy_set=policy_set,
            base=base,
            core=core,
            resources={
                (e.uid.type, e.uid.id): e.model_dump(mode="json")
                for e in entities
                if e.uid.type not in _CORE_TYPES and e.uid.type != USER_TYPE
            },
            full=full,
            users=users,
            user_json={uid: e.model_dump(mode="json") for uid, e in users.items()},
            user_groups={
                uid: frozenset(p.id for p in e.parents if p.type == GROUP_TYPE) for uid, e in users.items()
            },
            id_by_position={f"policy{i}": p.id for i, p in enumerate(policies)},
        )
        ids = tuple(p.id for p in policies)
        log.debug("compiled generation %s: %d policies, %d entities", generation, len(ids), len(entities))
        return CompiledPolicies(generation=generation, policy_ids=ids, handle=handle)

    def decide(self, compiled: CompiledPolicies, requests: Sequence[Request]) -> list[Decision]:
        """Decide in request order; requests sharing principal, groups and extras go in one batch call."""
        handle = compiled.handle
        if not isinstance(handle, _CedarHandle):
            raise PolicyCompileError("compiled policies were not built by CedarEngine")
        batches: dict[_DeltaKey, list[int]] = {}
        for index, req in enumerate(requests):
            extras = _extras_key(req)
            principal = user_id(req.principal)
            stored = handle.user_groups.get(principal)
            precompiled = (
                stored is not None and req.groups is not None and extras == "[]" and req.groups <= stored
            )
            key = (principal, None if precompiled else req.groups, extras, precompiled)
            batches.setdefault(key, []).append(index)
        results: list[Decision | None] = [None] * len(requests)
        for key, indices in batches.items():
            batch = [requests[i] for i in indices]
            for index, decision in zip(
                indices, self._decide_batch(handle, compiled.generation, key, batch), strict=True
            ):
                results[index] = decision
        return [d for d in results if d is not None]

    def _decide_batch(
        self, handle: _CedarHandle, generation: int, key: _DeltaKey, batch: list[Request]
    ) -> list[Decision]:
        principal, groups, extras, precompiled = key
        if precompiled:
            entities = handle.full
        else:
            base = handle.base
            delta: list[object] = [_user_json(handle, principal, groups)]
            if extras != "[]":
                delta.extend(json.loads(extras))
            if len(batch) == 1:  # the smallest slice: roles and groups plus just the one resource
                base = handle.core
                resource = handle.resources.get((batch[0].resource.type, batch[0].resource.id))
                if resource is not None:
                    delta.append(resource)
            # stored facts were validated at load; only app-supplied extras still need the schema
            check = handle.schema if extras != "[]" else None
            try:
                entities = base.with_added_json_str(json.dumps(delta), check)
            except ValueError as exc:
                return _deny_all(len(batch), f"request entities invalid: {exc}", generation)
        cedar_requests = [
            {
                "principal": {"type": USER_TYPE, "id": principal},
                "action": _uid_json(req.action.uid),
                "resource": _uid_json(req.resource),
                "context": dict(req.context),
            }
            for req in batch
        ]
        try:
            answers = cedarpy.is_authorized_batch(cedar_requests, handle.policy_set, entities, handle.schema)
        except ValueError as exc:
            return _deny_all(len(batch), f"evaluation failed: {exc}", generation)
        return [
            Decision(
                allow=answer.allowed,
                reasons=tuple(handle.id_by_position.get(r, r) for r in answer.diagnostics.reasons),
                errors=tuple(str(e) for e in answer.diagnostics.errors),
                generation=generation,
            )
            for answer in answers
        ]

    def validate(self, policies: Sequence[PolicyText], schema: str) -> tuple[str, ...]:
        """Type-check each policy against ``schema``; messages are prefixed with the stored policy id."""
        try:
            parsed_schema = cedarpy.Schema.from_str(schema)
        except ValueError as exc:
            return (f"schema: {exc}",)
        problems: list[str] = []
        for policy in policies:
            try:
                result = cedarpy.validate_policies(policy.text, parsed_schema)
            except ValueError as exc:
                problems.append(f"{policy.id}: {exc}")
                continue
            problems.extend(f"{policy.id}: {err.error}" for err in result.errors)
        return tuple(problems)
