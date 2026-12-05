from __future__ import annotations

from datetime import UTC, datetime

import pytest
from hermes_access_admin.domain.changes import (
    AddPolicy,
    AssignMembership,
    ChangeOp,
    ChangeSet,
    MarkGone,
    RemoveEntity,
    UpsertEntity,
)
from hermes_access_admin.domain.errors import ConflictError
from hermes_access_admin.domain.reports import StoreState
from hermes_access_admin.services.publisher import build_snapshot
from hermes_access_admin.services.state_ops import apply_change
from hermes_access_client.domain.refs import EntityRef

NOW = datetime(2026, 1, 1, tzinfo=UTC)
ALICE = EntityRef("Hermes::User", "alice@example.com")
FAMILY = EntityRef("Hermes::Role", "family")
VIEWER = EntityRef("Hermes::Role", "viewer")
KIDS = EntityRef("Hermes::Group", "local:kids")
ASSISTANT = EntityRef("Hermes::Profile", "assistant")


def _state(*ops: ChangeOp) -> StoreState:
    return apply_change(StoreState(generation=7), ChangeSet(ops=ops))


def test_users_are_keyed_by_lower_case_email() -> None:
    state = _state(AssignMembership(member=EntityRef("Hermes::User", "Alice@Example.com"), parent=FAMILY))
    assert [e.ref for e in state.entities if e.ref.type == "Hermes::User"] == [ALICE]


def test_membership_cycles_and_bad_pairs_are_conflicts() -> None:
    chain = _state(AssignMembership(member=FAMILY, parent=VIEWER))
    with pytest.raises(ConflictError, match="cycle"):
        apply_change(chain, ChangeSet(ops=(AssignMembership(member=VIEWER, parent=FAMILY),)))
    with pytest.raises(ConflictError):
        apply_change(chain, ChangeSet(ops=(AssignMembership(member=ASSISTANT, parent=FAMILY),)))


def test_removing_an_entity_removes_its_edges() -> None:
    state = _state(AssignMembership(member=ALICE, parent=FAMILY))
    after = apply_change(state, ChangeSet(ops=(RemoveEntity(entity=FAMILY),)))
    assert next(e for e in after.entities if e.ref == ALICE).parents == ()


def test_snapshot_closures_follow_user_group_and_role_chains() -> None:
    household = EntityRef("Hermes::Profile", "household")
    state = _state(
        AssignMembership(member=ALICE, parent=KIDS),
        AssignMembership(member=KIDS, parent=FAMILY),
        AssignMembership(member=FAMILY, parent=VIEWER),
        UpsertEntity(entity=ASSISTANT, attrs={}),
        UpsertEntity(entity=household, attrs={}),
        MarkGone(entity=household),
        AddPolicy(id="p", text="permit(principal, action, resource);", owner="admin"),
    )
    snapshot = build_snapshot(state, published_at=NOW)
    assert snapshot.generation == 7
    assert snapshot.roles_index == {"alice@example.com": ("family", "viewer")}
    assert snapshot.group_roles == {"local:kids": ("family", "viewer")}
    profiles = [e.uid.id for e in snapshot.entities if e.uid.type == "Hermes::Profile"]
    assert profiles == ["assistant"]
    assert [p.id for p in snapshot.policies] == ["p"]
    assert "namespace Hermes" in snapshot.schema_text
