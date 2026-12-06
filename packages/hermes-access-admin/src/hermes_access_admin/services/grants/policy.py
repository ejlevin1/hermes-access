"""``GrantPolicy`` -> one admin-owned Cedar policy, validated by the real engine before it is stored."""

from __future__ import annotations

import hashlib
import logging

from hermes_access_client.app import default_engine
from hermes_access_client.domain.hermes_schema import merged_schema
from hermes_access_client.domain.refs import GROUP_TYPE, ROLE_TYPE, USER_TYPE, EntityRef
from hermes_access_client.domain.snapshot import PolicyText

from hermes_access_admin.domain.changes import GrantPolicy
from hermes_access_admin.domain.errors import ConflictError, ValidationFailedError
from hermes_access_admin.domain.records import OWNER_ADMIN
from hermes_access_admin.domain.reports import PolicyRecord
from hermes_access_admin.services.publisher import app_schema_fragments
from hermes_access_admin.services.working import WorkingState

_log = logging.getLogger(__name__)
_PRINCIPAL_TYPES = (USER_TYPE, GROUP_TYPE, ROLE_TYPE)
_ID_DIGITS = 12


def _quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _uid(ref: EntityRef) -> str:
    return f"{ref.type}::{_quote(ref.id)}"


def _principal_clause(principal: EntityRef) -> str:
    if principal.type not in _PRINCIPAL_TYPES:
        raise ValidationFailedError(f"principal: {principal} must be a user, group or role")
    if principal.type == USER_TYPE:
        return f"principal == {_uid(EntityRef(USER_TYPE, principal.id.lower()))}"
    return f"principal in {_uid(principal)}"


def _resource_clause(op: GrantPolicy) -> str:
    if op.resource is None:
        return f"resource is {op.resource_type}"
    if op.resource.type != op.resource_type:
        raise ValidationFailedError(f"resource: {op.resource} is not a {op.resource_type}")
    return f"resource == {_uid(op.resource)}"


def grant_policy_text(op: GrantPolicy) -> str:
    """The Cedar statement of ``op`` (``permit``/``forbid`` over ``Hermes::Action::"<action>"``)."""
    action = f"Hermes::Action::{_quote(op.action)}"
    principal = _principal_clause(op.principal)
    return f"{op.effect} ({principal}, action == {action}, {_resource_clause(op)});"


def _policy_id(op: GrantPolicy, text: str) -> str:
    if op.id is not None:
        if not op.id.strip():
            raise ValidationFailedError("id: must not be empty")
        return op.id
    return "grant-" + hashlib.sha256(text.encode()).hexdigest()[:_ID_DIGITS]


def _validate(work: WorkingState, policy_id: str, text: str) -> None:
    fragments = app_schema_fragments(tuple(work.apps[k] for k in sorted(work.apps)))
    problems = default_engine().validate((PolicyText(id=policy_id, text=text),), merged_schema(fragments))
    if problems:
        _log.info("grant %s refused: %s", policy_id, problems)
        raise ValidationFailedError("action: " + "; ".join(problems))


def grant_policy(work: WorkingState, op: GrantPolicy) -> None:
    """Add the policy of ``op`` (id generated when None); ``ConflictError`` on a duplicate id."""
    text = grant_policy_text(op)
    policy_id = _policy_id(op, text)
    if policy_id in work.policies:
        raise ConflictError(f"policy {policy_id!r} already exists")
    _validate(work, policy_id, text)
    work.policies[policy_id] = PolicyRecord(id=policy_id, text=text, owner=OWNER_ADMIN)
