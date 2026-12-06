"""Landing links and the Entra group sync."""

from __future__ import annotations

import pytest
from hermes_access_admin.domain.changes import (
    AssignMembership,
    ChangeOp,
    ChangeSet,
    RemoveLink,
    SyncEntraGroups,
    UpsertEntity,
    UpsertLink,
)
from hermes_access_admin.domain.errors import NotFoundError, ValidationFailedError
from hermes_access_admin.domain.records import (
    OWNER_SYNC_ENTRA,
    EntraGroup,
    LinkRecord,
    UserInfo,
)
from hermes_access_admin.domain.reports import StoreState
from hermes_access_admin.services.grants.links import visible_links
from hermes_access_admin.services.state_ops import apply_change
from hermes_access_client.domain.refs import EntityRef

ALICE = EntityRef("Hermes::User", "alice@example.com")
BOB = EntityRef("Hermes::User", "bob@example.com")
FAMILY = EntityRef("Hermes::Role", "family")
PARENT = EntityRef("Hermes::Role", "parents")
GROUP = EntityRef("Hermes::Group", "g-1")
OTHER = EntityRef("Hermes::Group", "g-2")
EG1 = EntraGroup(id="g-1", name="Family")
EG2 = EntraGroup(id="g-2", name="Kids")
URL = "https://example.com/x"


def _apply(state: StoreState, *ops: ChangeOp) -> StoreState:
    return apply_change(state, ChangeSet(ops=ops))


def _link(
    link_id: str, *, title: str | None = None, position: int = 0, roles: tuple[str, ...] = ()
) -> LinkRecord:
    return LinkRecord(id=link_id, title=title or link_id.title(), url=URL, position=position, roles=roles)


def _base() -> StoreState:
    return _apply(
        StoreState(generation=0),
        UpsertEntity(entity=ALICE, attrs={}),
        UpsertEntity(entity=BOB, attrs={}),
        AssignMembership(member=ALICE, parent=GROUP),
        AssignMembership(member=GROUP, parent=PARENT),
        AssignMembership(member=PARENT, parent=FAMILY),
        AssignMembership(member=BOB, parent=EntityRef("Hermes::Role", "guest")),
    )


def _parents(state: StoreState, ref: EntityRef) -> tuple[EntityRef, ...]:
    return next(e.parents for e in state.entities if e.ref == ref)


def test_upsert_replace_and_remove() -> None:
    state = _apply(_base(), UpsertLink(link=_link("a")))
    state = _apply(state, UpsertLink(link=_link("a", title="Renamed")))
    assert [x.title for x in state.links] == ["Renamed"]
    assert _apply(state, RemoveLink(id="a")).links == ()
    with pytest.raises(NotFoundError):
        _apply(state, RemoveLink(id="zzz"))


@pytest.mark.parametrize(
    ("link", "field"),
    [
        (LinkRecord(id="a", title="A", url="javascript:alert(1)"), "url"),
        (LinkRecord(id="a", title="A", url="https://"), "url"),
        (LinkRecord(id="a", title="  ", url=URL), "title"),
        (LinkRecord(id="a", title="A", url=URL, roles=("nope",)), "roles"),
    ],
)
def test_invalid_links_are_refused(link: LinkRecord, field: str) -> None:
    with pytest.raises(ValidationFailedError, match=field):
        _apply(_base(), UpsertLink(link=link))


def test_visibility_everyone_roles_closure_and_order() -> None:
    state = _apply(
        _base(),
        UpsertLink(link=_link("z", position=1)),
        UpsertLink(link=_link("b", position=2, roles=("family",))),
        UpsertLink(link=_link("a", position=2)),
        UpsertLink(link=_link("g", position=0, roles=("guest",))),
    )
    # alice reaches family through group -> parents -> family; she does not hold guest
    assert [x.id for x in visible_links(state, "Alice@example.com")] == ["z", "a", "b"]
    assert [x.id for x in visible_links(state, "bob@example.com")] == ["g", "z", "a"]


def test_disabled_and_unknown_users_see_nothing() -> None:
    state = _apply(_base(), UpsertLink(link=_link("z")))
    assert visible_links(state, "nobody@example.com") == ()
    disabled = StoreState(
        generation=state.generation,
        entities=state.entities,
        links=state.links,
        users=(UserInfo(email="alice@example.com", state="disabled"),),
    )
    assert visible_links(disabled, "alice@example.com") == ()
    assert [x.id for x in visible_links(disabled, "bob@example.com")] == ["z"]


def _edge_owner(state: StoreState, member: EntityRef, parent: EntityRef) -> str | None:
    return next((o.owner for o in state.membership_owners if (o.member, o.parent) == (member, parent)), None)


def test_sync_adds_groups_and_marks_owner() -> None:
    state = _apply(_base(), SyncEntraGroups(email="Alice@example.com", groups=(EG1, EG2)))
    assert _edge_owner(state, ALICE, OTHER) == OWNER_SYNC_ENTRA
    group = next(e for e in state.entities if e.ref == OTHER)
    assert group.attrs == {"kind": "entra", "name": "Kids"}
    assert OTHER in _parents(state, ALICE)


def test_sync_replaces_only_that_users_sync_edges() -> None:
    state = _apply(_base(), SyncEntraGroups(email="bob@example.com", groups=(EG1,)))
    state = _apply(state, AssignMembership(member=BOB, parent=FAMILY))
    state = _apply(state, SyncEntraGroups(email="bob@example.com", groups=(EG2,)))
    assert GROUP not in _parents(state, BOB) and OTHER in _parents(state, BOB)
    assert FAMILY in _parents(state, BOB)  # admin edge kept
    assert GROUP in _parents(state, ALICE)  # other user (admin edge) untouched
    assert _edge_owner(state, BOB, OTHER) == OWNER_SYNC_ENTRA
    assert _edge_owner(state, BOB, GROUP) is None


def test_sync_keeps_admin_edge_to_same_group() -> None:
    state = _apply(_base(), AssignMembership(member=BOB, parent=GROUP))
    state = _apply(state, SyncEntraGroups(email="bob@example.com", groups=()))
    assert GROUP in _parents(state, BOB)


def test_sync_unknown_user_is_not_found() -> None:
    with pytest.raises(NotFoundError):
        _apply(_base(), SyncEntraGroups(email="nobody@example.com", groups=(EG1,)))
