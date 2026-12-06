"""Store v2 contract: new ops round-trip, migration v2 is lossless, dispatch reaches the lane stubs."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest
from hermes_access_admin.adapters.sqlite_schema import (
    CURRENT_VERSION,
    MIGRATIONS,
    ensure_current,
    stored_version,
)
from hermes_access_admin.domain.changes import (
    Actor,
    ApplyDefaultRolesToAll,
    AssignMembership,
    ChangeOp,
    ChangeSet,
    GrantPolicy,
    ProvisionUser,
    RegisterApp,
    RemoveLink,
    SetDefaultRoles,
    SetUserState,
    SyncEntraGroups,
    UpsertLink,
)
from hermes_access_admin.domain.errors import (
    ConflictError,
    GenerationMovedError,
    OwnershipError,
    SchemaVersionError,
)
from hermes_access_admin.domain.records import (
    OWNER_SYNC_ENTRA,
    EntityOwner,
    EntraGroup,
    LinkRecord,
    MembershipOwner,
    UserInfo,
    app_owner,
)
from hermes_access_admin.domain.reports import EntityRecord, StoreState
from hermes_access_admin.services.grants.links import visible_links
from hermes_access_admin.services.grants.policy import grant_policy_text
from hermes_access_admin.services.ownership import check_ownership
from hermes_access_admin.services.state_ops import apply_change
from hermes_access_client.domain.manifest_v2 import ManifestV2
from hermes_access_client.domain.refs import EntityRef
from pydantic import TypeAdapter

ALICE = EntityRef("Hermes::User", "alice@example.com")
FAMILY = EntityRef("Hermes::Role", "family")
ENTRA = EntityRef("Hermes::Group", "00000000-0000-0000-0000-000000000001")
ASSISTANT = EntityRef("Hermes::Profile", "assistant")
AT = datetime(2026, 1, 2, tzinfo=UTC)
LINK = LinkRecord(id="example-app", title="ExampleApp", url="https://example.com/app", roles=("family",))
NEW_OPS: tuple[ChangeOp, ...] = (
    ProvisionUser(email="alice@example.com", name="Alice", state="invited", at=AT),
    ProvisionUser(email="bob@example.com"),
    SetUserState(email="alice@example.com", state="disabled"),
    SetDefaultRoles(roles=("family",)),
    ApplyDefaultRolesToAll(),
    GrantPolicy(principal=FAMILY, action="profile.view", resource=ASSISTANT, resource_type="Hermes::Profile"),
    GrantPolicy(
        id="g1", effect="forbid", principal=ALICE, action="board.view", resource_type="Hermes::Board"
    ),
    UpsertLink(link=LINK),
    RemoveLink(id="example-app"),
    SyncEntraGroups(email="alice@example.com", groups=(EntraGroup(id=ENTRA.id, name="Family"),)),
)


def test_every_new_op_round_trips_through_changeset_json() -> None:
    adapter = TypeAdapter(ChangeSet)
    change = ChangeSet(ops=NEW_OPS)
    assert adapter.validate_json(adapter.dump_json(change)) == change


def test_register_app_accepts_a_v2_manifest_and_round_trips() -> None:
    manifest = ManifestV2(app="example-app", namespace="ExampleApp", schema="namespace ExampleApp {}")
    change = ChangeSet(ops=(RegisterApp(manifest=manifest),))
    adapter = TypeAdapter(ChangeSet)
    back = adapter.validate_json(adapter.dump_json(change))
    assert back == change
    assert isinstance(back.ops[0], RegisterApp)
    assert isinstance(back.ops[0].manifest, ManifestV2)


def test_old_actor_call_sites_stay_valid() -> None:
    actor = Actor(kind="cli", name="alice@example.com")
    assert (actor.session_id, actor.via, actor.override_reason) == (None, None, None)


def test_new_errors_carry_their_fields() -> None:
    owned = OwnershipError('Hermes::Role::"family"', app_owner("example-app"), "remove_entity")
    assert owned.object == 'Hermes::Role::"family"'
    assert (owned.owner, owned.op) == ("app:example-app", "remove_entity")
    moved = GenerationMovedError(3, 5)
    assert isinstance(moved, ConflictError)
    assert (moved.expected, moved.actual) == (3, 5)


def test_store_state_v2_fields_default_and_owner_helpers() -> None:
    state = StoreState(
        generation=1,
        users=(UserInfo(email="alice@example.com", state="invited"),),
        entity_owners=(EntityOwner(ref=FAMILY, owner=app_owner("example-app")),),
        membership_owners=(MembershipOwner(member=ALICE, parent=ENTRA, owner=OWNER_SYNC_ENTRA),),
    )
    assert StoreState(generation=0).links == ()
    assert StoreState(generation=0).default_roles == ()
    assert state.user("alice@example.com") == UserInfo(email="alice@example.com", state="invited")
    assert state.user("bob@example.com") is None
    assert state.owner_of(FAMILY) == "app:example-app"
    assert state.owner_of(ALICE) == "admin"
    assert state.membership_owner(ALICE, ENTRA) == "sync:entra"
    assert state.membership_owner(ALICE, FAMILY) == "admin"


def test_old_ops_keep_v2_facts_of_untouched_rows() -> None:
    state = StoreState(
        generation=1,
        entities=(EntityRecord(ref=ALICE, attrs={"email": ALICE.id, "attrs": []}, parents=(ENTRA,)),),
        users=(UserInfo(email=ALICE.id, name="Alice"),),
        membership_owners=(MembershipOwner(member=ALICE, parent=ENTRA, owner=OWNER_SYNC_ENTRA),),
        default_roles=("family",),
        links=(LINK,),
    )
    after = apply_change(state, ChangeSet(ops=(AssignMembership(member=ALICE, parent=FAMILY),)))
    assert after.users == state.users
    assert after.membership_owners == state.membership_owners
    assert (after.default_roles, after.links) == (("family",), (LINK,))


@pytest.mark.parametrize("op", NEW_OPS, ids=lambda op: op.op)
def test_new_ops_dispatch_to_the_lane_stubs(op: ChangeOp) -> None:
    with pytest.raises(NotImplementedError):
        apply_change(StoreState(generation=0), ChangeSet(ops=(op,)))


def test_registering_a_v2_manifest_reaches_the_roles_stub() -> None:
    manifest = ManifestV2(app="example-app", namespace="ExampleApp", schema="namespace ExampleApp {}")
    with pytest.raises(NotImplementedError):
        apply_change(StoreState(generation=0), ChangeSet(ops=(RegisterApp(manifest=manifest),)))


def test_grant_link_and_ownership_helpers_are_stubs() -> None:
    with pytest.raises(NotImplementedError):
        grant_policy_text(NEW_OPS[5])  # type: ignore[arg-type]
    with pytest.raises(NotImplementedError):
        visible_links(StoreState(generation=0), "alice@example.com")
    with pytest.raises(NotImplementedError):
        check_ownership(StoreState(generation=0), NEW_OPS[0], Actor(kind="web", name="alice@example.com"))


# -- migration v2 ------------------------------------------------------------------------------------


def _v1_store(path: Path) -> None:
    """A store exactly as schema v1 code wrote it, with a user, a group, a role and an edge."""
    with sqlite3.connect(path) as conn:
        for statement in MIGRATIONS[0][1]:
            conn.execute(statement)
        conn.execute("INSERT INTO meta (key, value) VALUES ('schema_version', '1')")
        conn.execute("UPDATE meta SET value = '7' WHERE key = 'generation'")
        conn.execute("INSERT INTO users (id) VALUES ('alice@example.com')")
        conn.execute("INSERT INTO roles (id) VALUES ('family')")
        conn.execute("INSERT INTO groups (id, kind) VALUES ('local:kids', 'local')")
        conn.execute(
            "INSERT INTO memberships (member_type, member_id, parent_type, parent_id) "
            "VALUES ('Hermes::User', 'alice@example.com', 'Hermes::Role', 'family')"
        )


@pytest.mark.adapter
def test_v1_store_migrates_to_v2_losslessly(tmp_path: Path) -> None:
    path = tmp_path / "store.sqlite"
    _v1_store(path)
    with sqlite3.connect(path) as conn:
        ensure_current(conn)
        assert stored_version(conn) == CURRENT_VERSION == 2
        assert conn.execute("SELECT value FROM meta WHERE key='generation'").fetchone() == ("7",)
        cols = "id, owner, state, name, first_seen, defaults_applied_at"
        user = conn.execute(f"SELECT {cols} FROM users").fetchall()
        assert [row[:5] for row in user] == [("alice@example.com", "admin", "active", None, None)]
        assert user[0][5] is not None
        assert conn.execute("SELECT id, owner FROM roles").fetchall() == [("family", "admin")]
        groups = conn.execute("SELECT id, kind, owner FROM groups").fetchall()
        assert groups == [("local:kids", "local", "admin")]
        assert conn.execute("SELECT member_id, parent_id, owner FROM memberships").fetchall() == [
            ("alice@example.com", "family", "admin")
        ]
        assert conn.execute("SELECT key, value_json FROM settings").fetchall() == [("default_roles", "[]")]
        assert conn.execute("SELECT COUNT(*) FROM links").fetchone() == (0,)
        assert "via" in {row[1] for row in conn.execute("PRAGMA table_info(audit)")}


@pytest.mark.adapter
def test_new_rows_get_v2_defaults_and_states_are_checked(tmp_path: Path) -> None:
    with sqlite3.connect(tmp_path / "store.sqlite") as conn:
        ensure_current(conn)
        conn.execute("INSERT INTO users (id) VALUES ('bob@example.com')")
        assert conn.execute("SELECT owner, state, defaults_applied_at FROM users").fetchall() == [
            ("admin", "active", None)
        ]
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE users SET state = 'gone'")


@pytest.mark.adapter
def test_a_v3_store_is_refused(tmp_path: Path) -> None:
    with sqlite3.connect(tmp_path / "store.sqlite") as conn:
        ensure_current(conn)
        conn.execute("UPDATE meta SET value = '3' WHERE key = 'schema_version'")
        with pytest.raises(SchemaVersionError):
            ensure_current(conn)
