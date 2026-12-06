"""The users/links/defaults/grant tools: the ops they build, the read mapping and the ownership error."""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import hermes_access_plugin
import pytest
import yaml
from hermes_access_admin.domain.changes import (
    ApplyDefaultRolesToAll,
    GrantPolicy,
    RemoveLink,
    SetDefaultRoles,
    SetUserState,
    UpsertLink,
)
from hermes_access_admin.domain.errors import OwnershipError
from hermes_access_admin.domain.records import LinkRecord
from hermes_access_admin.domain.reports import UserView
from hermes_access_client.domain.refs import EntityRef
from hermes_access_plugin.registration import register_tools
from hermes_access_plugin.testing import FakeAdmin, FakeCtx, World
from hermes_access_plugin.tools.catalog import TOOLS

LINK = LinkRecord(id="docs", title="Docs", url="https://example.com/docs", roles=("family",))
GRANT = {
    "principal": {"kind": "user", "id": "Alice@Example.com"},
    "action": "profile.view",
    "resource_type": "Hermes::Profile",
    "resource": {"kind": "profile", "id": "household"},
}

NEW_WRITES: dict[str, dict[str, Any]] = {
    "access_grant": GRANT,
    "access_link_upsert": {"id": "docs", "title": "Docs", "url": "https://example.com/docs"},
    "access_link_remove": {"id": "docs"},
    "access_user_state": {"email": "alice@example.com", "state": "disabled"},
    "access_default_roles_set": {"roles": ["family"]},
    "access_default_roles_apply": {},
}


@dataclass
class UserAdmin(FakeAdmin):
    """FakeAdmin plus the v2 reads and an optional refusal."""

    refuse: Exception | None = None
    seen: list[tuple[str, Any]] = field(default_factory=list)

    def apply(self, change: Any, *, dry_run: bool, actor: Any, reason: str, **_kw: Any) -> Any:
        if self.refuse is not None:
            raise self.refuse
        return super().apply(change, dry_run=dry_run, actor=actor, reason=reason)

    def user_view(self, email: str) -> UserView:
        self.seen.append(("user_view", email))
        return UserView(email=email, state="active")

    def list_users(self) -> tuple[UserView, ...]:
        self.seen.append(("list_users", None))
        return (UserView(email="alice@example.com", state="active"),)

    def list_links(self) -> tuple[LinkRecord, ...]:
        self.seen.append(("list_links", None))
        return (LINK,)

    def visible_links(self, email: str) -> tuple[LinkRecord, ...]:
        self.seen.append(("visible_links", email))
        return (LINK,)

    def default_roles(self) -> tuple[str, ...]:
        self.seen.append(("default_roles", None))
        return ("family",)


@pytest.fixture
def uworld(world: World) -> World:
    world.admin = UserAdmin()
    return world


def user_admin(world: World) -> UserAdmin:
    assert isinstance(world.admin, UserAdmin)
    return world.admin


def call(world: World, tool: str, args: dict[str, Any]) -> dict[str, Any]:
    ctx = FakeCtx("assistant")
    register_tools(ctx, world.deps())
    world.admin.calls.clear()
    return json.loads(ctx.tools[tool]["handler"](args, task_id="t"))


def last_apply(world: World) -> tuple[Any, bool, Any, str]:
    name, payload = world.admin.calls[-1]
    assert name == "apply"
    return payload


def test_plugin_yaml_lists_exactly_the_registered_tools() -> None:
    path = Path(hermes_access_plugin.__file__).parent.parent / "plugin.yaml"
    manifest = yaml.safe_load(path.read_text())
    assert sorted(manifest["provides_tools"]) == sorted(s.name for s in TOOLS)
    assert set(NEW_WRITES) <= set(manifest["provides_tools"])


@pytest.mark.parametrize("tool", sorted(NEW_WRITES))
def test_new_writes_need_a_reason_and_default_to_dry_run(uworld: World, tool: str) -> None:
    out = call(uworld, tool, NEW_WRITES[tool])
    assert out["ok"] is False
    assert "reason" in out["error"]
    out = call(uworld, tool, {**NEW_WRITES[tool], "reason": "why"})
    assert out["ok"] is True
    ops, dry_run, actor, reason = last_apply(uworld)
    assert dry_run is True
    assert (actor.kind, actor.session_id, reason) == ("agent", "sess-1", "why")
    assert actor.override_reason is None
    assert len(ops.ops) == 1


def test_new_writes_build_the_right_ops(uworld: World) -> None:
    expected: dict[str, object] = {
        "access_grant": GrantPolicy(
            principal=EntityRef("Hermes::User", "alice@example.com"),
            action="profile.view",
            resource=EntityRef("Hermes::Profile", "household"),
            resource_type="Hermes::Profile",
        ),
        "access_link_upsert": UpsertLink(
            link=LinkRecord(id="docs", title="Docs", url="https://example.com/docs")
        ),
        "access_link_remove": RemoveLink(id="docs"),
        "access_user_state": SetUserState(email="alice@example.com", state="disabled"),
        "access_default_roles_set": SetDefaultRoles(roles=("family",)),
        "access_default_roles_apply": ApplyDefaultRolesToAll(),
    }
    for tool, args in NEW_WRITES.items():
        call(uworld, tool, {**args, "reason": "r", "dry_run": False})
        ops, dry_run, _actor, _reason = last_apply(uworld)
        assert ops.ops == (expected[tool],), tool
        assert dry_run is False


def test_grant_any_resource_and_forbid(uworld: World) -> None:
    args = {
        "principal": {"kind": "group", "id": "g-1"},
        "action": "board.view",
        "resource_type": "Hermes::Board",
        "effect": "forbid",
        "id": "no-boards",
        "reason": "r",
    }
    assert call(uworld, "access_grant", args)["ok"] is True
    (op,) = last_apply(uworld)[0].ops
    assert (op.effect, op.resource, op.id) == ("forbid", None, "no-boards")


def test_grant_rejects_a_profile_as_principal(uworld: World) -> None:
    bad = {**GRANT, "principal": {"kind": "profile", "id": "x"}, "reason": "r"}
    assert call(uworld, "access_grant", bad)["ok"] is False


def test_read_tools(uworld: World) -> None:
    emailed = call(uworld, "access_users", {"email": "Alice@Example.com"})
    assert emailed["result"]["email"] == "alice@example.com"
    assert call(uworld, "access_users", {})["result"][0]["state"] == "active"
    assert call(uworld, "access_links", {})["result"][0]["id"] == "docs"
    assert call(uworld, "access_links", {"email": "alice@example.com"})["result"][0]["id"] == "docs"
    assert call(uworld, "access_default_roles", {})["result"] == ["family"]
    assert [name for name, _ in user_admin(uworld).seen] == [
        "user_view",
        "list_users",
        "list_links",
        "visible_links",
        "default_roles",
    ]


@pytest.mark.parametrize("tool", sorted(NEW_WRITES))
def test_ownership_error_names_the_owner_and_never_overrides(uworld: World, tool: str) -> None:
    user_admin(uworld).refuse = OwnershipError("Hermes::Role::example-app-user", "app:example-app", "remove")
    out = call(uworld, tool, {**NEW_WRITES[tool], "reason": "r"})
    assert out["ok"] is False
    assert "app:example-app" in out["error"]
    assert "cannot override" in out["error"]


def test_ownership_error_on_an_existing_tool(uworld: World) -> None:
    user_admin(uworld).refuse = OwnershipError("policy example-app-p", "app:example-app", "remove_policy")
    out = call(uworld, "access_policy_remove", {"id": "example-app-p", "reason": "r", "dry_run": False})
    assert out["ok"] is False
    assert "app:example-app" in out["error"]
