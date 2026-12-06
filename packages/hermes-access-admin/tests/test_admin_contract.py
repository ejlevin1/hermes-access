"""Contract tests of the admin package: change sets, reports, ports and the stub surface later lanes fill."""

from __future__ import annotations

import inspect
from datetime import UTC, datetime
from pathlib import Path

import pytest
from hermes_access_admin.adapters.file_sink import FileSnapshotSink
from hermes_access_admin.adapters.hermes_inventory import FsHermesInventory
from hermes_access_admin.adapters.sqlite_repository import SqliteAccessRepository
from hermes_access_admin.app import build_admin
from hermes_access_admin.domain.changes import (
    Actor,
    AddPolicy,
    AssignMembership,
    ChangeSet,
    RegisterApp,
    RemoveApp,
    RemoveEntity,
    RemoveMembership,
    RemovePolicy,
    SetAttr,
    SetPolicyEnabled,
    UnsetAttr,
    UpsertEntity,
)
from hermes_access_admin.domain.errors import (
    AccessAdminError,
    ConflictError,
    InventoryError,
    NotFoundError,
    PublishError,
    StoreError,
    ValidationFailedError,
)
from hermes_access_admin.domain.reports import (
    DoctorCheck,
    DoctorReport,
    ImpactEntry,
    ImpactReport,
    StoreState,
    ValidationIssue,
    ValidationReport,
)
from hermes_access_admin.services import impact, publisher, sync, validator
from hermes_access_admin.services.admin_service import AdminService
from hermes_access_admin.services.api import AdminApi
from hermes_access_client.domain.hermes_schema import merged_schema
from hermes_access_client.domain.manifest import parse_manifest
from hermes_access_client.domain.refs import ActionRef, EntityRef
from hermes_access_client.domain.settings import parse_settings
from pydantic import TypeAdapter, ValidationError

ALICE = EntityRef("Hermes::User", "alice@example.com")
FAMILY = EntityRef("Hermes::Role", "family")
ASSISTANT = EntityRef("Hermes::Profile", "assistant")
MANIFEST = parse_manifest(
    {"app": "example-app", "namespace": "ExampleApp", "schema": "namespace ExampleApp {}"}
)

ALL_OPS = ChangeSet(
    ops=(
        AssignMembership(member=ALICE, parent=FAMILY),
        RemoveMembership(member=ALICE, parent=FAMILY),
        SetAttr(entity=ASSISTANT, name="tags", value=["home", "work"]),
        UnsetAttr(entity=ASSISTANT, name="description"),
        UpsertEntity(entity=ASSISTANT, attrs={"tier": "standard", "risk": "none", "tags": []}),
        RemoveEntity(entity=ASSISTANT),
        AddPolicy(id="p1", text="permit(principal, action, resource);", owner="admin"),
        SetPolicyEnabled(id="p1", enabled=False),
        RemovePolicy(id="p1"),
        RegisterApp(manifest=MANIFEST),
        RemoveApp(name="example-app"),
    )
)


def test_change_set_round_trips_through_json() -> None:
    adapter = TypeAdapter(ChangeSet)
    assert adapter.validate_json(adapter.dump_json(ALL_OPS)) == ALL_OPS


def test_change_set_json_is_tagged_by_op() -> None:
    adapter = TypeAdapter(ChangeSet)
    raw = '{"ops": [{"op": "remove_policy", "id": "p1"}]}'
    assert adapter.validate_json(raw) == ChangeSet(ops=(RemovePolicy(id="p1"),))
    with pytest.raises(ValidationError):
        adapter.validate_json('{"ops": [{"op": "drop_table", "id": "p1"}]}')


def test_ops_are_frozen() -> None:
    op = RemovePolicy(id="p1")
    with pytest.raises(AttributeError):
        op.id = "p2"  # pyright: ignore[reportAttributeAccessIssue]


def test_actor_kinds() -> None:
    assert Actor(kind="agent", name="assistant", session_id="s1").session_id == "s1"
    assert Actor(kind="cli", name="alice@example.com").session_id is None
    web = TypeAdapter(Actor).validate_python({"kind": "web", "name": "alice@example.com", "via": "portal"})
    assert (web.via, web.override_reason) == ("portal", None)
    with pytest.raises(ValidationError):
        TypeAdapter(Actor).validate_python({"kind": "robot", "name": "x"})


@pytest.mark.parametrize(
    "error", [StoreError, NotFoundError, ConflictError, ValidationFailedError, PublishError, InventoryError]
)
def test_admin_errors_share_one_base(error: type[AccessAdminError]) -> None:
    assert issubclass(error, AccessAdminError)


def test_report_properties() -> None:
    flip = ImpactEntry(
        principal="alice@example.com",
        action=ActionRef("Hermes", "profile.view"),
        resource=ASSISTANT,
        before=False,
        after=True,
    )
    assert ImpactReport(gained=(flip,), evaluated=1).changed
    assert not ImpactReport().changed
    assert DoctorReport(checks=(DoctorCheck(name="store", ok=True),)).ok
    assert not DoctorReport(checks=(DoctorCheck(name="store", ok=False, detail="locked"),)).ok
    assert ValidationReport().ok
    assert not ValidationReport(issues=(ValidationIssue(code="schema", message="bad"),)).ok


API_METHODS = [
    "sync",
    "list_entities",
    "show_entity",
    "apply",
    "impact",
    "list_policies",
    "show_policy",
    "run_policy_tests",
    "check",
    "audit",
    "publish",
    "doctor",
    "list_apps",
    "show_app",
]


@pytest.mark.parametrize("name", API_METHODS)
def test_admin_service_matches_admin_api(name: str) -> None:
    assert inspect.signature(getattr(AdminService, name)) == inspect.signature(getattr(AdminApi, name))


def test_apply_signature_is_keyword_only() -> None:
    params = inspect.signature(AdminApi.apply).parameters
    assert [p for p in params if params[p].kind is inspect.Parameter.KEYWORD_ONLY] == [
        "dry_run",
        "actor",
        "reason",
        "expected_generation",
    ]


def test_build_admin_wires_an_admin_service(tmp_path: Path) -> None:
    settings = parse_settings(
        {
            "store": {"path": str(tmp_path / "s.sqlite")},
            "snapshot": {
                "sinks": [{"kind": "file", "path": str(tmp_path / "x.json")}],
                "source": {"kind": "file", "path": str(tmp_path / "x.json")},
            },
            "inventory": {"hermes_home": str(tmp_path / "home")},
        }
    )
    service = build_admin(settings)
    assert isinstance(service, AdminService)
    assert service.list_policies() == ()


def test_adapters_construct_on_their_paths(tmp_path: Path) -> None:
    assert SqliteAccessRepository(tmp_path / "s.sqlite").load_state().generation == 0
    assert FileSnapshotSink(tmp_path / "x.json").status().generation is None
    assert FsHermesInventory(tmp_path).profiles() == ()


def test_services_are_implemented() -> None:
    state = StoreState(generation=0)
    assert validator.validate_manifest(MANIFEST).ok
    assert validator.validate_policies((), merged_schema()).ok
    assert not validator.validate_snapshot(Path("missing-snapshot.json")).ok
    assert publisher.build_snapshot(state, published_at=datetime.now(UTC)).generation == 0
    assert sync.plan_sync(state, ()).ops == ()
    assert callable(impact.compute_impact)
