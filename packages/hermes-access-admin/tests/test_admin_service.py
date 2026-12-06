from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from hermes_access_admin.adapters.file_sink import FileSnapshotSink
from hermes_access_admin.adapters.hermes_inventory import FsHermesInventory
from hermes_access_admin.adapters.sqlite_repository import SqliteAccessRepository
from hermes_access_admin.domain.changes import (
    Actor,
    AddPolicy,
    AssignMembership,
    ChangeOp,
    ChangeSet,
    RegisterApp,
    RemoveApp,
    SetAttr,
    SetPolicyEnabled,
)
from hermes_access_admin.domain.errors import (
    ConflictError,
    GenerationMovedError,
    NotFoundError,
    PublishError,
    ValidationFailedError,
)
from hermes_access_admin.domain.reports import CheckRequest
from hermes_access_admin.ports import SnapshotSink
from hermes_access_admin.services import admin_service
from hermes_access_admin.services.admin_service import AdminService
from hermes_access_client.adapters.cedar_engine import CedarEngine
from hermes_access_client.domain.manifest import Manifest
from hermes_access_client.domain.refs import ActionRef, EntityRef
from hermes_access_client.domain.settings import AccessSettings, parse_settings
from hermes_access_client.domain.snapshot import Snapshot, parse_snapshot_json

ALICE = EntityRef("Hermes::User", "alice@example.com")
BOB = EntityRef("Hermes::User", "bob@example.com")
FAMILY = EntityRef("Hermes::Role", "family")
ASSISTANT = EntityRef("Hermes::Profile", "assistant")
HOUSEHOLD = EntityRef("Hermes::Profile", "household")
ACTOR = Actor(kind="cli", name="alice@example.com")
VIEW = ActionRef("Hermes", "profile.view")
FEATURE = ActionRef("ExampleApp", "feature.use")
VIEW_FAMILY = (
    'permit(principal in Hermes::Role::"family", action == Hermes::Action::"profile.view", '
    "resource is Hermes::Profile);"
)
FORBID_HOUSEHOLD = (
    'forbid(principal, action == Hermes::Action::"profile.view", resource == Hermes::Profile::"household");'
)
Make = Callable[..., Manifest]


class FakeClock:
    def now(self) -> float:
        return 1_767_225_600.0


class FailingSink:
    """A sink that fails until ``healthy`` is set, then delegates."""

    def __init__(self, inner: SnapshotSink) -> None:
        self.inner = inner
        self.healthy = False

    def publish(self, snapshot: Snapshot) -> str:
        if not self.healthy:
            raise PublishError("sink offline")
        return self.inner.publish(snapshot)

    def status(self):
        return self.inner.status()  # pyright: ignore[reportUnknownVariableType, reportUnknownMemberType]


class Env:
    def __init__(self, tmp_path: Path, home: Path, log_denials: str = "none") -> None:
        self.snapshot_path = tmp_path / "out" / "snapshot.json"
        self.home = home
        self.settings: AccessSettings = parse_settings(
            {
                "store": {"path": str(tmp_path / "store.sqlite")},
                "snapshot": {
                    "sinks": [{"kind": "file", "path": str(self.snapshot_path)}],
                    "source": {"kind": "file", "path": str(self.snapshot_path)},
                },
                "inventory": {"hermes_home": str(home)},
                "audit": {"log_denials": log_denials},
            }
        )
        self.sink = FileSnapshotSink(self.snapshot_path)
        self.repo = SqliteAccessRepository(self.settings.store.path)
        self.service = self.build((self.sink,))

    def build(self, sinks: tuple[SnapshotSink, ...]) -> AdminService:
        return AdminService(
            repository=self.repo,
            sinks=sinks,
            inventory=FsHermesInventory(self.home),
            engine=CedarEngine(),
            clock=FakeClock(),
            settings=self.settings,
        )

    def apply(self, *ops: ChangeOp, dry_run: bool = False):
        return self.service.apply(ChangeSet(ops=ops), dry_run=dry_run, actor=ACTOR, reason="test")

    def published(self) -> Snapshot:
        return parse_snapshot_json(self.snapshot_path.read_bytes())


@pytest.fixture
def env(tmp_path: Path, home: Path) -> Env:
    return Env(tmp_path, home)


def _family_can_view() -> tuple[ChangeOp, ...]:
    return (
        AssignMembership(member=ALICE, parent=FAMILY),
        AddPolicy(id="family-view", text=VIEW_FAMILY, owner="admin"),
    )


def test_sync_creates_inventory_entities_and_publishes(env: Env) -> None:
    report = env.service.sync()
    assert {r.id for r in report.added} == {"default", "assistant", "household", "main"}
    assert report.generation == 1
    assert [e.ref.id for e in env.service.list_entities("profile")] == ["assistant", "default", "household"]
    assert env.published().generation == 1
    again = env.service.sync()
    assert again.added == () and again.generation is None and again.unchanged == 4


def test_sync_marks_vanished_gone_keeps_attrs_and_revives(env: Env, home: Path) -> None:
    env.service.sync()
    env.apply(SetAttr(entity=HOUSEHOLD, name="tier", value="premium"))
    shutil.rmtree(home / "profiles" / "household")
    report = env.service.sync()
    assert report.removed == (HOUSEHOLD,)
    gone = env.service.show_entity("profile", "household")
    assert gone.gone and gone.attrs["tier"] == "premium"
    assert "household" not in {e.uid.id for e in env.published().entities if e.uid.type == "Hermes::Profile"}
    (home / "profiles" / "household").mkdir()
    env.service.sync()
    back = env.service.show_entity("profile", "household")
    assert not back.gone and back.attrs["tier"] == "premium"


def test_apply_writes_audits_and_publishes(env: Env) -> None:
    env.service.sync()
    result = env.apply(*_family_can_view())
    assert (result.applied, result.published, result.generation) == (True, True, 2)
    snapshot = env.published()
    assert snapshot.generation == 2
    assert snapshot.roles_index == {"alice@example.com": ("family",)}
    assert [p.id for p in snapshot.policies] == ["family-view"]
    assert env.service.audit(None, "alice@example.com")[0].generation == 2


def test_impact_reports_gains_and_losses_in_a_stable_order(env: Env) -> None:
    env.service.sync()
    env.apply(*_family_can_view())
    gain = env.apply(AssignMembership(member=BOB, parent=FAMILY), dry_run=True)
    assert gain.applied is False and gain.generation is None
    assert [(e.principal, e.resource.id) for e in gain.impact.gained] == [
        ("bob@example.com", "assistant"),
        ("bob@example.com", "default"),
        ("bob@example.com", "household"),
    ]
    assert env.service.list_entities("user")[0].ref == ALICE  # dry run wrote nothing
    loss = env.service.impact(
        ChangeSet(ops=(AddPolicy(id="no-household", text=FORBID_HOUSEHOLD, owner="admin"),))
    )
    assert [(e.principal, e.resource.id) for e in loss.lost] == [("alice@example.com", "household")]
    assert loss.evaluated > 0 and not loss.gained


def test_admin_forbid_wins_and_check_names_deciding_policies(env: Env) -> None:
    env.service.sync()
    env.apply(*_family_can_view(), AddPolicy(id="no-household", text=FORBID_HOUSEHOLD, owner="admin"))
    allowed = env.service.check(
        CheckRequest(email="alice@example.com", groups=frozenset(), action=VIEW, resource=ASSISTANT)
    )
    assert (allowed.allow, allowed.policy_ids, allowed.generation) == (True, ("family-view",), 2)
    denied = env.service.check(
        CheckRequest(email="alice@example.com", groups=frozenset(), action=VIEW, resource=HOUSEHOLD)
    )
    assert (denied.allow, denied.policy_ids) == (False, ("no-household",))


def test_check_with_unknown_groups_fails_closed_when_a_forbid_mentions_groups(env: Env) -> None:
    env.service.sync()
    forbid = 'forbid(principal in Hermes::Group::"local:kids", action, resource is Hermes::Profile);'
    env.apply(*_family_can_view(), AddPolicy(id="kids-out", text=forbid, owner="admin"))
    request = CheckRequest(email="alice@example.com", groups=None, action=VIEW, resource=ASSISTANT)
    result = env.service.check(request)
    assert (result.allow, result.policy_ids) == (False, ("groups-unknown",))


def test_invalid_policy_is_rejected_and_audited(env: Env) -> None:
    env.service.sync()
    bad = AddPolicy(
        id="bad",
        text="permit(principal, action, resource is Hermes::Profile) when { resource.nope };",
        owner="admin",
    )
    with pytest.raises(ValidationFailedError, match="bad"):
        env.apply(bad)
    assert env.repo.load_state().policies == ()
    assert env.service.audit(None, None)[0].outcome == "rejected"
    assert env.repo.load_state().generation == 1


def test_unknown_membership_target_and_conflicts_are_typed_errors(env: Env) -> None:
    with pytest.raises(NotFoundError):
        env.apply(SetAttr(entity=ASSISTANT, name="tier", value="x"))
    env.apply(AddPolicy(id="p", text="permit(principal, action, resource);", owner="admin"))
    with pytest.raises(ConflictError):
        env.apply(AddPolicy(id="p", text="permit(principal, action, resource);", owner="admin"))


def test_register_app_installs_editable_default_policies_and_publishes_the_schema(
    env: Env, make_manifest: Make
) -> None:
    env.service.sync()
    result = env.apply(RegisterApp(manifest=make_manifest()))
    assert result.applied
    policy = env.service.show_policy("example-feature")
    assert policy.owner == "app:example-app"
    assert [a.name for a in env.service.list_apps()] == ["example-app"]
    assert "namespace ExampleApp" in env.published().schema_text
    assert [(a.name, a.namespace) for a in env.published().apps] == [("example-app", "ExampleApp")]
    env.apply(SetPolicyEnabled(id="example-feature", enabled=False))
    assert not env.service.show_policy("example-feature").enabled
    assert env.published().policies == ()


def test_failing_manifest_test_blocks_apply(
    env: Env, make_manifest: Make, feature_test: Callable[..., dict[str, object]]
) -> None:
    env.service.sync()
    env.apply(AssignMembership(member=ALICE, parent=FAMILY))
    manifest = make_manifest(
        tests=[
            feature_test("alice-allowed", "alice@example.com", "allow"),
            feature_test("bob-denied", "bob@example.com", "deny"),
        ]
    )
    ok = env.apply(RegisterApp(manifest=manifest))
    assert ok.applied and all(t.passed for t in ok.tests)
    before = env.repo.load_state().generation
    revoke = env.apply(SetPolicyEnabled(id="example-feature", enabled=False))
    assert revoke.applied is False
    assert [t.name for t in revoke.tests if not t.passed] == ["alice-allowed"]
    assert env.repo.load_state().generation == before
    assert env.service.audit(None, None)[0].outcome == "rejected"
    assert [t.passed for t in env.service.run_policy_tests(None)] == [True, True]
    assert [t.name for t in env.service.run_policy_tests("example-feature")] == ["alice-allowed"]


def test_app_removal_and_schema_update_are_refused_while_a_policy_uses_the_action(
    env: Env, make_manifest: Make
) -> None:
    env.service.sync()
    env.apply(RegisterApp(manifest=make_manifest()))
    uses = 'permit(principal, action == ExampleApp::Action::"feature.use", resource is Hermes::Profile);'
    env.apply(AddPolicy(id="admin-uses-feature", text=uses, owner="admin"))
    with pytest.raises(ValidationFailedError, match="admin-uses-feature"):
        env.apply(RemoveApp(name="example-app"))
    dropped = make_manifest(schema="namespace ExampleApp {}")
    with pytest.raises(ValidationFailedError, match="admin-uses-feature"):
        env.apply(RegisterApp(manifest=dropped))
    assert [a.name for a in env.service.list_apps()] == ["example-app"]


def test_registering_a_foreign_namespace_is_refused(env: Env, make_manifest: Make) -> None:
    env.apply(RegisterApp(manifest=make_manifest()))
    other = make_manifest()
    clash = other.model_copy(update={"app": "other-app", "default_policies": ()})
    with pytest.raises(ConflictError, match="example-app"):
        env.apply(RegisterApp(manifest=clash))


def test_publish_failure_leaves_the_change_committed_and_the_next_publish_repairs(env: Env) -> None:
    flaky = FailingSink(env.sink)
    service = env.build((flaky,))
    result = service.apply(ChangeSet(ops=_family_can_view()), dry_run=False, actor=ACTOR, reason="t")
    assert result.applied and not result.published
    assert not env.snapshot_path.exists()
    assert not service.doctor().ok
    flaky.healthy = True
    published = service.publish()
    latest = env.repo.load_state().generation  # the post-write sync of the inventory is one more generation
    assert latest > (result.generation or 0)
    assert published.generation == latest
    assert env.published().generation == latest
    assert service.doctor().ok


def test_doctor_flags_relative_paths_and_loose_modes(env: Env) -> None:
    env.service.sync()
    assert env.service.doctor().ok
    env.snapshot_path.chmod(0o644)
    report = env.service.doctor()
    assert [c.name for c in report.checks if not c.ok] == [f"snapshot-mode file:{env.snapshot_path}"]


def test_denials_are_audited_per_log_denials_setting(tmp_path: Path, home: Path) -> None:
    env_all = Env(tmp_path / "a", home, log_denials="all")
    env_none = Env(tmp_path / "n", home, log_denials="none")
    env_sample = Env(tmp_path / "s", home, log_denials="sample")
    request = CheckRequest(email="bob@example.com", groups=frozenset(), action=VIEW, resource=ASSISTANT)
    for e in (env_all, env_none, env_sample):
        for _ in range(11):
            e.service.check(request)

    def count(e: Env) -> int:
        return len([x for x in e.service.audit(None, None) if x.outcome == "denied"])

    assert (count(env_all), count(env_none), count(env_sample)) == (11, 0, 2)


def test_unknown_names_raise_not_found(env: Env) -> None:
    for call in (
        lambda: env.service.show_entity("user", "nobody@example.com"),
        lambda: env.service.show_policy("nope"),
        lambda: env.service.show_app("nope"),
    ):
        with pytest.raises(NotFoundError):
            call()


# -- store v2 contract (lane contract) ---------------------------------------------------------------


def test_apply_with_a_moved_expected_generation_writes_nothing(env: Env) -> None:
    env.apply(*_family_can_view())
    generation = env.service.generation()
    with pytest.raises(GenerationMovedError) as caught:
        env.service.apply(
            ChangeSet(ops=(AssignMembership(member=BOB, parent=FAMILY),)),
            dry_run=False,
            actor=ACTOR,
            reason="stale",
            expected_generation=generation - 1,
        )
    assert (caught.value.expected, caught.value.actual) == (generation - 1, generation)
    assert env.service.generation() == generation


def test_apply_with_the_current_expected_generation_applies(env: Env) -> None:
    result = env.service.apply(
        ChangeSet(ops=_family_can_view()),
        dry_run=False,
        actor=ACTOR,
        reason="fresh",
        expected_generation=env.service.generation(),
    )
    assert result.applied


def test_v2_reads_default_on_a_fresh_store(env: Env) -> None:
    assert env.service.default_roles() == ()
    assert env.service.list_links() == ()
    assert env.service.generation() == 0


def test_visible_links_delegates_to_grants_links(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    """INTENDED-CHANGE (lane grants): stub pin replaced by the real delegation.

    AdminService.visible_links hands the loaded store state and the email to
    services/grants/links.visible_links and returns its result unchanged.
    """
    calls: list[str] = []

    def fake(state: object, email: str) -> tuple[()]:
        calls.append(email)
        return ()

    monkeypatch.setattr(admin_service, "visible_links", fake)
    assert env.service.visible_links("alice@example.com") == ()
    assert calls == ["alice@example.com"]
