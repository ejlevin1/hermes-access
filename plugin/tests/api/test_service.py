"""``AccessApiService`` over a stub AdminApi (fast), and over the real AdminService on a tmp store."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from hermes_access_admin.app import build_admin
from hermes_access_admin.domain import changes as ch
from hermes_access_admin.domain.errors import (
    ConflictError,
    GenerationMovedError,
    NotFoundError,
    OwnershipError,
    ValidationFailedError,
)
from hermes_access_client.domain.access_api import (
    ChangesPreviewRequest,
    ChangesRequest,
    EntraGroupBody,
    EntraGroupsRequest,
    EntraSyncRequest,
    EntraSyncUser,
)
from hermes_access_client.domain.refs import EntityRef
from hermes_access_plugin.api.errors import ApiError
from hermes_access_plugin.api.mapping import to_change_op
from hermes_access_plugin.api.service import AccessApiService
from hermes_access_plugin.ports import VerifiedIdentity
from hermes_access_plugin.testing import make_settings

if TYPE_CHECKING:
    from hermes_access_plugin.api.fakes import StubAdmin

ALICE = VerifiedIdentity(email="alice@example.com", aud_kind="portal", exp=1.0)
BOB = VerifiedIdentity(email="bob@example.com", aud_kind="admin", exp=1.0)
ALL_OPS: list[dict[str, object]] = [
    {
        "op": "assign_membership",
        "member": {"type": "Hermes::User", "id": "Alice@Example.com"},
        "parent": {"type": "Hermes::Role", "id": "member"},
    },
    {
        "op": "remove_membership",
        "member": {"type": "Hermes::User", "id": "alice@example.com"},
        "parent": {"type": "Hermes::Role", "id": "member"},
    },
    {
        "op": "upsert_entity",
        "entity": {"type": "Hermes::Role", "id": "member"},
        "attrs": {"description": "d"},
    },
    {"op": "remove_entity", "entity": {"type": "Hermes::Group", "id": "g"}},
    {"op": "set_policy_enabled", "id": "p", "enabled": True},
    {"op": "remove_policy", "id": "p"},
    {
        "op": "grant_policy",
        "principal": {"type": "Hermes::Role", "id": "member"},
        "action": "profile.view",
        "resource_type": "Hermes::Profile",
    },
    {"op": "provision_user", "email": "New@Example.com"},
    {"op": "set_user_state", "email": "alice@example.com", "state": "disabled"},
    {"op": "set_default_roles", "roles": ["member"]},
    {"op": "apply_default_roles_to_all"},
    {"op": "upsert_link", "link": {"id": "docs", "title": "Docs", "url": "https://docs.example.com"}},
    {"op": "remove_link", "id": "docs"},
]


def test_every_allowed_op_maps_to_the_admin_op_of_the_same_tag() -> None:
    request = ChangesPreviewRequest.model_validate({"ops": ALL_OPS})
    mapped = [to_change_op(op) for op in request.ops]
    assert [m.op for m in mapped] == [o["op"] for o in ALL_OPS]
    assert isinstance(mapped[0], ch.AssignMembership)
    assert mapped[0].member.id == "alice@example.com"
    assert isinstance(mapped[7], ch.ProvisionUser)
    assert (mapped[7].email, mapped[7].state) == ("new@example.com", "invited")


def test_upsert_entity_is_limited_to_roles_and_groups() -> None:
    op = ChangesPreviewRequest.model_validate(
        {"ops": [{"op": "upsert_entity", "entity": {"type": "Hermes::Profile", "id": "assistant"}}]}
    ).ops[0]
    with pytest.raises(ApiError) as caught:
        to_change_op(op)
    assert caught.value.status == 422


def test_me_provisions_as_a_web_actor(stub_admin: StubAdmin) -> None:
    body = AccessApiService(stub_admin).me(ALICE)  # type: ignore[arg-type]
    assert (body.email, body.provisioned, body.roles) == ("alice@example.com", True, ("member",))
    actor = stub_admin.calls[0][1][2]
    assert (actor.kind, actor.name, actor.via) == ("web", "alice@example.com", "portal")


def test_disabled_user_is_refused(stub_admin: StubAdmin) -> None:
    stub_admin.state = "disabled"
    service = AccessApiService(stub_admin)  # type: ignore[arg-type]
    with pytest.raises(ApiError) as caught:
        service.me(ALICE)
    assert (caught.value.status, caught.value.code) == (403, "user_disabled")
    with pytest.raises(ApiError):
        service.my_entra_groups(ALICE, EntraGroupsRequest(groups=()))
    assert not [c for c in stub_admin.calls if c[0] == "apply"]


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (GenerationMovedError(1, 2), 409, "generation_moved"),
        (OwnershipError("Hermes::Role::x", "app:example-app", "remove_entity"), 409, "owned"),
        (ConflictError("duplicate"), 409, "conflict"),
        (NotFoundError("gone"), 404, "not_found"),
        (ValidationFailedError("bad"), 422, "validation"),
    ],
)
def test_admin_errors_map_to_the_error_table(
    stub_admin: StubAdmin, error: Exception, status: int, code: str
) -> None:
    stub_admin.raises["apply"] = error
    request = ChangesRequest.model_validate({"ops": ALL_OPS[4:5], "reason": "r", "expected_generation": 1})
    with pytest.raises(ApiError) as caught:
        AccessApiService(stub_admin).apply(BOB, request)  # type: ignore[arg-type]
    assert (caught.value.status, caught.value.code) == (status, code)


def test_apply_passes_actor_reason_and_generation(stub_admin: StubAdmin) -> None:
    request = ChangesRequest.model_validate(
        {"ops": ALL_OPS[4:5], "reason": "because", "expected_generation": 7}
    )
    result = AccessApiService(stub_admin).apply(BOB, request)  # type: ignore[arg-type]
    _, dry_run, actor, reason, expected = stub_admin.calls[-1][1]
    assert (result.applied, dry_run, reason, expected) == (True, False, "because", 7)
    assert (actor.kind, actor.name, actor.via) == ("web", "bob@example.com", "portal")


def test_preview_reports_ownership_and_validation_instead_of_failing(stub_admin: StubAdmin) -> None:
    service = AccessApiService(stub_admin)  # type: ignore[arg-type]
    request = ChangesPreviewRequest.model_validate({"ops": ALL_OPS[4:5]})
    stub_admin.raises["apply"] = OwnershipError("Hermes::Role::x", "app:example-app", "remove_entity")
    owned = service.preview(BOB, request)
    assert (owned.valid, owned.ownership[0].subject, owned.generation) == (False, "Hermes::Role::x", 7)
    stub_admin.raises["apply"] = ValidationFailedError("bad policy")
    invalid = service.preview(BOB, request)
    assert (invalid.valid, invalid.validation[0].message) == (False, "bad policy")
    del stub_admin.raises["apply"]
    ok = service.preview(BOB, request)
    assert (ok.valid, ok.impact.evaluated) == (True, 2)


def test_entra_sync_invites_unknown_users_in_one_change(stub_admin: StubAdmin) -> None:
    group = EntraGroupBody(id="g1", name="Team")
    body = EntraSyncRequest(
        users=(
            EntraSyncUser(email="Alice@Example.com", groups=(group,)),
            EntraSyncUser(email="New@Example.com", display_name="New", groups=()),
        )
    )
    result = AccessApiService(stub_admin).sync_entra(BOB, body)  # type: ignore[arg-type]
    change, dry_run, _, _, _ = stub_admin.calls[-1][1]
    assert (result.users, dry_run) == (2, False)
    assert [op.op for op in change.ops] == ["sync_entra_groups", "provision_user", "sync_entra_groups"]
    assert AccessApiService(stub_admin).sync_entra(BOB, EntraSyncRequest(users=())).generation is None  # type: ignore[arg-type]


def test_reads_convert_the_admin_records(stub_admin: StubAdmin) -> None:
    service = AccessApiService(stub_admin)  # type: ignore[arg-type]
    assert service.roles().roles[0].description == "d"
    assert service.groups().groups[0].kind == "local"
    assert service.default_roles().generation == 7
    assert service.links().links[0].roles == ("member",)
    assert service.user("Alice@Example.com").email == "alice@example.com"
    assert service.my_apps(ALICE).apps[0].id == "docs"  # type: ignore[arg-type]


def test_first_visit_with_the_real_admin_provisions_with_default_roles_once(tmp_path: Path) -> None:
    admin = build_admin(make_settings(tmp_path, ("assistant",)))
    service = AccessApiService(admin)
    change = ch.ChangeSet(
        ops=(
            ch.UpsertEntity(entity=EntityRef("Hermes::Role", "member"), attrs={"description": ""}),
            ch.SetDefaultRoles(roles=("member",)),
        )
    )
    admin.apply(change, dry_run=False, actor=ch.Actor(kind="cli", name="test"), reason="seed")
    first = service.me(ALICE)
    assert (first.provisioned, first.state, first.roles) == (True, "active", ("member",))
    generation = admin.generation()
    second = service.me(ALICE)
    assert (second.provisioned, second.roles) == (False, ("member",))
    assert admin.generation() == generation


def test_entra_sync_provisions_a_duplicate_unknown_email_once(stub_admin: StubAdmin) -> None:
    body = EntraSyncRequest(
        users=(
            EntraSyncUser(email="New@Example.com", groups=()),
            EntraSyncUser(email="new@example.com", groups=()),
        )
    )
    AccessApiService(stub_admin).sync_entra(BOB, body)  # type: ignore[arg-type]
    change = stub_admin.calls[-1][1][0]
    assert [op.op for op in change.ops].count("provision_user") == 1
