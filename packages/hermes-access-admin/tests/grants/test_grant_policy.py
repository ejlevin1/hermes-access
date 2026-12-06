"""GrantPolicy: Cedar text, ids, validation and real-engine decisions."""

from __future__ import annotations

import pytest
from hermes_access_admin.domain.changes import (
    AssignMembership,
    ChangeSet,
    GrantPolicy,
    UpsertEntity,
)
from hermes_access_admin.domain.errors import ConflictError, ValidationFailedError
from hermes_access_admin.domain.reports import StoreState
from hermes_access_admin.services.grants.policy import grant_policy_text
from hermes_access_admin.services.publisher import (
    enabled_policies,
    merged_state_schema,
    snapshot_entities,
)
from hermes_access_admin.services.state_ops import apply_change
from hermes_access_client.app import default_engine
from hermes_access_client.domain.decision import Request
from hermes_access_client.domain.refs import ActionRef, EntityRef

ALICE = EntityRef("Hermes::User", "alice@example.com")
BOB = EntityRef("Hermes::User", "bob@example.com")
GROUP = EntityRef("Hermes::Group", "g-1")
ROLE = EntityRef("Hermes::Role", "family")
ASSISTANT = EntityRef("Hermes::Profile", "assistant")
HOUSEHOLD = EntityRef("Hermes::Profile", "household")
_PROFILE = "Hermes::Profile"


def _base() -> StoreState:
    ops = (
        UpsertEntity(entity=ASSISTANT, attrs={}),
        UpsertEntity(entity=HOUSEHOLD, attrs={}),
        AssignMembership(member=ALICE, parent=GROUP),
        AssignMembership(member=GROUP, parent=ROLE),
        AssignMembership(member=BOB, parent=ROLE),
    )
    return apply_change(StoreState(generation=0), ChangeSet(ops=ops))


def _grant(*ops: GrantPolicy) -> StoreState:
    return apply_change(_base(), ChangeSet(ops=ops))


def _allowed(state: StoreState, who: str, groups: frozenset[str], resource: EntityRef) -> bool:
    engine = default_engine()
    compiled = engine.load(enabled_policies(state), merged_state_schema(state), snapshot_entities(state))
    req = Request(
        principal=who,
        groups=groups,
        action=ActionRef("Hermes", "profile.view"),
        resource=resource,
        context={"client": "t", "app": "x"},
    )
    return engine.decide(compiled, [req])[0].allow


def _profile_grant(principal: EntityRef, resource: EntityRef | None = None) -> GrantPolicy:
    return GrantPolicy(principal=principal, action="profile.view", resource=resource, resource_type=_PROFILE)


def test_text_per_principal_kind() -> None:
    assert grant_policy_text(_profile_grant(ALICE, ASSISTANT)) == (
        'permit (principal == Hermes::User::"alice@example.com", '
        'action == Hermes::Action::"profile.view", resource == Hermes::Profile::"assistant");'
    )
    assert "principal in Hermes::Group::" in grant_policy_text(_profile_grant(GROUP, ASSISTANT))
    assert "principal in Hermes::Role::" in grant_policy_text(_profile_grant(ROLE, ASSISTANT))


def test_any_resource_uses_is_and_default_id_is_hash() -> None:
    state = _grant(_profile_grant(ROLE))
    (policy,) = state.policies
    assert policy.text.endswith("resource is Hermes::Profile);")
    assert policy.id.startswith("grant-") and len(policy.id) == len("grant-") + 12
    assert policy.owner == "admin"


def test_user_grant_allows_only_that_user() -> None:
    state = _grant(_profile_grant(ALICE, ASSISTANT))
    assert _allowed(state, ALICE.id, frozenset(), ASSISTANT)
    assert not _allowed(state, BOB.id, frozenset(), ASSISTANT)
    assert not _allowed(state, ALICE.id, frozenset(), HOUSEHOLD)


def test_group_grant_and_role_grant() -> None:
    state = _grant(_profile_grant(GROUP, ASSISTANT))
    assert _allowed(state, ALICE.id, frozenset({GROUP.id}), ASSISTANT)
    assert not _allowed(state, BOB.id, frozenset(), ASSISTANT)
    role = _grant(_profile_grant(ROLE))
    assert _allowed(role, BOB.id, frozenset(), HOUSEHOLD)
    assert _allowed(role, ALICE.id, frozenset({GROUP.id}), ASSISTANT)


def test_forbid_beats_permit() -> None:
    forbid = GrantPolicy(
        effect="forbid", principal=BOB, action="profile.view", resource=ASSISTANT, resource_type=_PROFILE
    )
    state = _grant(_profile_grant(ROLE), forbid)
    assert not _allowed(state, BOB.id, frozenset(), ASSISTANT)
    assert _allowed(state, BOB.id, frozenset(), HOUSEHOLD)


def test_duplicate_id_conflicts() -> None:
    op = GrantPolicy(id="g1", principal=ROLE, action="profile.view", resource_type=_PROFILE)
    state = _grant(op)
    with pytest.raises(ConflictError):
        apply_change(state, ChangeSet(ops=(op,)))
    same = _profile_grant(ROLE, ASSISTANT)
    once = apply_change(state, ChangeSet(ops=(same,)))
    with pytest.raises(ConflictError):
        apply_change(once, ChangeSet(ops=(same,)))


def test_unknown_action_is_refused_and_state_unchanged() -> None:
    base = _base()
    op = GrantPolicy(principal=ROLE, action="profile.destroy", resource_type=_PROFILE)
    with pytest.raises(ValidationFailedError, match="action"):
        apply_change(base, ChangeSet(ops=(op,)))
    assert base.policies == ()


def test_action_resource_type_mismatch_is_refused() -> None:
    op = GrantPolicy(principal=ROLE, action="board.view", resource_type=_PROFILE)
    with pytest.raises(ValidationFailedError):
        apply_change(_base(), ChangeSet(ops=(op,)))


def test_wrong_principal_or_resource_type_is_refused() -> None:
    with pytest.raises(ValidationFailedError, match="principal"):
        grant_policy_text(_profile_grant(ASSISTANT))
    with pytest.raises(ValidationFailedError, match="resource"):
        grant_policy_text(_profile_grant(ROLE, EntityRef("Hermes::Board", "main")))
