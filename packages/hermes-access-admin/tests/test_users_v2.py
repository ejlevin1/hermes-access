"""Store v2 users, Default roles, provisioning, ownership and snapshot exclusion (real SQLite on tmp_path)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from hermes_access_admin.adapters.file_sink import FileSnapshotSink
from hermes_access_admin.adapters.hermes_inventory import FsHermesInventory
from hermes_access_admin.adapters.sqlite_repository import SqliteAccessRepository
from hermes_access_admin.domain.changes import (
    Actor,
    ApplyDefaultRolesToAll,
    AssignMembership,
    ChangeOp,
    ChangeSet,
    ProvisionUser,
    RegisterApp,
    RemoveApp,
    RemoveEntity,
    RemoveMembership,
    SetDefaultRoles,
    SetPolicyEnabled,
    SetUserState,
    UpsertEntity,
)
from hermes_access_admin.domain.errors import NotFoundError, OwnershipError
from hermes_access_admin.domain.reports import StoreState
from hermes_access_admin.services.admin_service import AdminService
from hermes_access_client.adapters.cedar_engine import CedarEngine
from hermes_access_client.domain.manifest_v2 import LauncherDecl, ManifestV2, RoleDecl
from hermes_access_client.domain.refs import EntityRef
from hermes_access_client.domain.settings import parse_settings
from hermes_access_client.domain.snapshot import PolicyText, Snapshot, parse_snapshot_json

ALICE = EntityRef("Hermes::User", "alice@example.com")
FAMILY = EntityRef("Hermes::Role", "family")
GUEST = EntityRef("Hermes::Role", "guest")
EDITOR = EntityRef("Hermes::Role", "example-editor")
ADMIN = Actor(kind="cli", name="alice@example.com")
PORTAL = Actor(kind="web", name="alice@example.com", via="portal")
BREAK_GLASS = Actor(kind="cli", name="alice@example.com", override_reason="app removed upstream")
SCHEMA = "namespace ExampleApp {}"
POLICY = 'permit(principal in Hermes::Role::"family", action, resource);'
SEEN = datetime(2026, 3, 4, 5, 6, tzinfo=UTC)


class _Clock:
    def now(self) -> float:
        return 1_767_225_600.0


class World:
    def __init__(self, tmp_path: Path) -> None:
        self.snapshot_path = tmp_path / "out" / "snapshot.json"
        settings = parse_settings(
            {
                "store": {"path": str(tmp_path / "store.sqlite")},
                "snapshot": {
                    "sinks": [{"kind": "file", "path": str(self.snapshot_path)}],
                    "source": {"kind": "file", "path": str(self.snapshot_path)},
                },
                "inventory": {"hermes_home": str(tmp_path / "hermes")},
            }
        )
        self.repo = SqliteAccessRepository(settings.store.path)
        self.service = AdminService(
            repository=self.repo,
            sinks=(FileSnapshotSink(self.snapshot_path),),
            inventory=FsHermesInventory(tmp_path / "hermes"),
            engine=CedarEngine(),
            clock=_Clock(),
            settings=settings,
        )

    def apply(self, *ops: ChangeOp, actor: Actor = ADMIN) -> None:
        self.service.apply(ChangeSet(ops=ops), dry_run=False, actor=actor, reason="test")

    def state(self) -> StoreState:
        return self.repo.load_state()

    def snapshot(self) -> Snapshot:
        return parse_snapshot_json(self.snapshot_path.read_bytes())


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def _with_default_family(world: World) -> None:
    world.apply(UpsertEntity(entity=FAMILY, attrs={}), SetDefaultRoles(roles=("family",)))


def _app(*, roles: tuple[RoleDecl, ...] = (), launcher: bool = True) -> ManifestV2:
    return ManifestV2(
        app="example-app",
        namespace="ExampleApp",
        schema=SCHEMA,
        roles=roles,
        launcher=LauncherDecl(title="ExampleApp", url="https://example.com/app") if launcher else None,
    )


def _editor_app() -> ManifestV2:
    return _app(roles=(RoleDecl(id="example-editor", description="edits", parents=("family",)),))


# -- provisioning and Default roles ----------------------------------------------------------------------


def test_first_visit_creates_the_user_with_default_roles_in_one_audited_write(world: World) -> None:
    _with_default_family(world)
    before = world.service.generation()
    result = world.service.provision("Alice@Example.com", name="Alice", actor=PORTAL)
    assert result.provisioned
    assert result.generation == before + 1
    assert (result.user.email, result.user.state, result.user.name) == (
        "alice@example.com",
        "active",
        "Alice",
    )
    assert result.user.roles == ("family",)
    assert result.user.first_seen is not None
    assert result.user.defaults_applied_at is not None
    entry = world.service.audit(None, None)[0]
    assert (entry.actor.kind, entry.actor.via, entry.outcome) == ("web", "portal", "applied")


def test_second_visit_only_touches_last_seen(world: World) -> None:
    _with_default_family(world)
    world.service.provision("alice@example.com", name="Alice", actor=PORTAL)
    generation, audited = world.service.generation(), len(world.service.audit(None, None))
    again = world.service.provision("alice@example.com", name="Alice", actor=PORTAL)
    assert not again.provisioned
    assert again.generation is None
    assert again.user.last_seen is not None
    assert world.service.generation() == generation
    assert len(world.service.audit(None, None)) == audited


def test_an_invited_user_is_activated_by_the_first_visit_and_gets_defaults(world: World) -> None:
    _with_default_family(world)
    world.apply(ProvisionUser(email="bob@example.com", name="Bob", state="invited"))
    invited = world.service.user_view("bob@example.com")
    assert (invited.state, invited.roles, invited.defaults_applied_at) == ("invited", (), None)
    result = world.service.provision("bob@example.com", name=None, actor=PORTAL)
    assert result.provisioned
    assert (result.user.state, result.user.roles, result.user.name) == ("active", ("family",), "Bob")


def test_removed_default_role_sticks_and_a_changed_list_is_not_retroactive(world: World) -> None:
    _with_default_family(world)
    world.service.provision("alice@example.com", name=None, actor=PORTAL)
    world.apply(RemoveMembership(member=ALICE, parent=FAMILY), UpsertEntity(entity=GUEST, attrs={}))
    world.apply(SetDefaultRoles(roles=("family", "guest")))
    world.service.provision("alice@example.com", name=None, actor=PORTAL)
    assert world.service.user_view("alice@example.com").roles == ()


def test_apply_default_roles_to_all_skips_disabled_users_and_is_repeatable(world: World) -> None:
    world.apply(
        ProvisionUser(email="alice@example.com"),
        ProvisionUser(email="bob@example.com"),
        UpsertEntity(entity=FAMILY, attrs={}),
        SetUserState(email="bob@example.com", state="disabled"),
        SetDefaultRoles(roles=("family",)),
    )
    world.apply(ApplyDefaultRolesToAll())
    world.apply(ApplyDefaultRolesToAll())
    assert world.service.user_view("alice@example.com").roles == ("family",)
    assert world.service.user_view("bob@example.com").roles == ()


def test_default_roles_must_exist(world: World) -> None:
    with pytest.raises(NotFoundError):
        world.apply(SetDefaultRoles(roles=("nope",)))
    assert world.service.default_roles() == ()


def test_set_user_state_needs_an_existing_user(world: World) -> None:
    with pytest.raises(NotFoundError):
        world.apply(SetUserState(email="nobody@example.com", state="disabled"))


def test_disabled_user_is_left_out_of_the_snapshot_and_comes_back(world: World) -> None:
    _with_default_family(world)
    world.service.provision("alice@example.com", name=None, actor=PORTAL)
    world.apply(SetUserState(email="alice@example.com", state="disabled"))
    world.service.publish()
    snap = world.snapshot()
    assert ALICE.id not in snap.roles_index
    assert ALICE.id not in {e.uid.id for e in snap.entities}
    assert world.service.provision("alice@example.com", name=None, actor=PORTAL).user.state == "disabled"
    world.apply(SetUserState(email="alice@example.com", state="active"))
    world.service.publish()
    assert world.snapshot().roles_index[ALICE.id] == ("family",)


def test_users_list_is_sorted_and_unknown_users_are_not_found(world: World) -> None:
    world.apply(ProvisionUser(email="bob@example.com"), ProvisionUser(email="alice@example.com"))
    assert [u.email for u in world.service.list_users()] == ["alice@example.com", "bob@example.com"]
    with pytest.raises(NotFoundError):
        world.service.user_view("nobody@example.com")


# -- persistence -----------------------------------------------------------------------------------------


def test_every_v2_field_survives_a_reload(world: World) -> None:
    _with_default_family(world)
    world.apply(RegisterApp(manifest=_editor_app()))
    world.service.provision("alice@example.com", name="Alice", actor=PORTAL)
    state = SqliteAccessRepository(world.repo.path).load_state()
    assert state == world.state()
    assert state.default_roles == ("family",)
    assert state.owner_of(EDITOR) == "app:example-app"
    assert state.membership_owner(EDITOR, FAMILY) == "app:example-app"
    assert [(link.id, link.owner) for link in state.links] == [("example-app", "app:example-app")]
    info = state.user("alice@example.com")
    assert info is not None
    assert (info.name, info.state) == ("Alice", "active")


def test_touch_user_updates_last_seen_only(world: World) -> None:
    world.apply(ProvisionUser(email="alice@example.com"))
    generation, audited = world.state().generation, len(world.repo.audit(None, None))
    world.repo.touch_user("alice@example.com", SEEN)
    world.repo.touch_user("nobody@example.com", SEEN)
    state = world.state()
    info = state.user("alice@example.com")
    assert info is not None
    assert info.last_seen == SEEN
    assert state.generation == generation
    assert len(world.repo.audit(None, None)) == audited


# -- ownership -------------------------------------------------------------------------------------------


def test_registering_a_v2_manifest_creates_app_owned_roles_and_a_launcher(world: World) -> None:
    world.apply(RegisterApp(manifest=_editor_app()))
    state = world.state()
    assert state.owner_of(EDITOR) == "app:example-app"
    assert [link.id for link in state.links] == ["example-app"]
    assert state.links[0].owner == "app:example-app"


def test_updating_an_app_replaces_only_its_own_objects(world: World) -> None:
    world.apply(RegisterApp(manifest=_editor_app()), UpsertEntity(entity=GUEST, attrs={}))
    world.apply(AssignMembership(member=ALICE, parent=EDITOR))
    world.apply(RegisterApp(manifest=_app(roles=(RoleDecl(id="example-viewer"),), launcher=False)))
    state = world.state()
    ids = {e.ref.id for e in state.entities if e.ref.type == "Hermes::Role"}
    assert ids == {"example-viewer", "family", "guest"}
    assert state.links == ()
    assert world.service.user_view("alice@example.com").roles == ()


def test_remove_app_removes_its_roles_and_link(world: World) -> None:
    world.apply(RegisterApp(manifest=_editor_app()), AssignMembership(member=ALICE, parent=EDITOR))
    world.apply(RemoveApp(name="example-app"))
    state = world.state()
    assert all(e.ref != EDITOR for e in state.entities)
    assert state.links == ()
    assert state.entity_owners == ()


@pytest.mark.parametrize(
    "op",
    [
        RemoveEntity(entity=EDITOR),
        UpsertEntity(entity=EDITOR, attrs={"description": "mine"}),
        RemoveMembership(member=EDITOR, parent=FAMILY),
    ],
    ids=lambda op: op.op,
)
def test_foreign_owned_rows_refuse_and_the_refusal_is_audited(world: World, op: ChangeOp) -> None:
    world.apply(RegisterApp(manifest=_editor_app()))
    generation = world.service.generation()
    with pytest.raises(OwnershipError) as caught:
        world.apply(op)
    assert caught.value.owner == "app:example-app"
    assert world.service.generation() == generation
    assert world.service.audit(None, None)[0].outcome == "rejected"


def test_admin_may_add_users_to_app_roles_and_toggle_app_policies(world: World) -> None:
    manifest = ManifestV2(
        app="example-app",
        namespace="ExampleApp",
        schema=SCHEMA,
        default_policies=(PolicyText(id="example-p", text=POLICY),),
        roles=(RoleDecl(id="example-editor"),),
    )
    world.apply(RegisterApp(manifest=manifest))
    world.apply(
        AssignMembership(member=ALICE, parent=EDITOR), SetPolicyEnabled(id="example-p", enabled=False)
    )
    assert world.state().membership_owner(ALICE, EDITOR) == "admin"
    world.apply(RemoveMembership(member=ALICE, parent=EDITOR))


def test_register_app_cannot_claim_an_admin_role(world: World) -> None:
    world.apply(UpsertEntity(entity=EDITOR, attrs={}))
    with pytest.raises(OwnershipError):
        world.apply(RegisterApp(manifest=_editor_app()))


def test_cli_override_with_a_reason_passes_and_is_audited(world: World) -> None:
    world.apply(RegisterApp(manifest=_editor_app()))
    world.apply(RemoveEntity(entity=EDITOR), actor=BREAK_GLASS)
    entry = world.service.audit(None, None)[0]
    assert entry.outcome == "applied"
    assert "app removed upstream" in entry.reason
    assert all(e.ref != EDITOR for e in world.state().entities)


@pytest.mark.parametrize("kind", ["web", "agent"])
def test_web_and_agent_actors_never_override(world: World, kind: str) -> None:
    world.apply(RegisterApp(manifest=_editor_app()))
    actor = Actor(kind="web" if kind == "web" else "agent", name="x", override_reason="please")
    with pytest.raises(OwnershipError):
        world.apply(RemoveEntity(entity=EDITOR), actor=actor)


def test_cli_without_a_reason_does_not_override(world: World) -> None:
    world.apply(RegisterApp(manifest=_editor_app()))
    with pytest.raises(OwnershipError):
        world.apply(RemoveEntity(entity=EDITOR), actor=Actor(kind="cli", name="x", override_reason=" "))
