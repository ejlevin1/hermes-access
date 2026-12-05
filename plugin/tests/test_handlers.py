import json
from pathlib import Path
from typing import Any

import pytest
from hermes_access_admin.domain.changes import (
    AddPolicy,
    AssignMembership,
    RemoveMembership,
    RemovePolicy,
    SetAttr,
    SetPolicyEnabled,
    UnsetAttr,
)
from hermes_access_admin.domain.errors import NotFoundError
from hermes_access_client.domain.refs import EntityRef
from hermes_access_plugin.registration import register_tools
from hermes_access_plugin.testing import FakeCtx, World, make_settings

ALICE = {"kind": "user", "id": "alice@example.com"}
ROLE = {"kind": "role", "id": "operator"}
PROFILE = {"kind": "profile", "id": "household"}
ALICE_REF = EntityRef("Hermes::User", "alice@example.com")
ROLE_REF = EntityRef("Hermes::Role", "operator")
PROFILE_REF = EntityRef("Hermes::Profile", "household")
POLICY = "permit(principal, action, resource);"

WRITES: dict[str, dict[str, Any]] = {
    "access_assign": {"member": ALICE, "parent": ROLE},
    "access_remove": {"member": ALICE, "parent": ROLE},
    "access_set_attr": {"entity": PROFILE, "name": "sensitivity", "value": "private"},
    "access_policy_add": {"id": "p1", "text": POLICY},
    "access_policy_enable": {"id": "p1"},
    "access_policy_disable": {"id": "p1"},
    "access_policy_remove": {"id": "p1"},
}


def call(world: World, tool: str, args: dict[str, Any], profile: str = "assistant") -> dict[str, Any]:
    ctx = FakeCtx(profile)
    register_tools(ctx, world.deps())
    world.admin.calls.clear()
    return json.loads(ctx.tools[tool]["handler"](args, task_id="t"))


def last_apply(world: World) -> tuple[Any, bool, Any, str]:
    name, payload = world.admin.calls[-1]
    assert name == "apply"
    return payload


@pytest.mark.parametrize("tool", sorted(WRITES))
def test_write_requires_reason(world: World, tool: str) -> None:
    out = call(world, tool, dict(WRITES[tool]))
    assert out["ok"] is False
    assert "reason" in out["error"]
    assert world.admin.calls == []


@pytest.mark.parametrize("tool", sorted(WRITES))
def test_write_rejects_blank_reason(world: World, tool: str) -> None:
    out = call(world, tool, {**WRITES[tool], "reason": "   "})
    assert out["ok"] is False
    assert world.admin.calls == []


@pytest.mark.parametrize("tool", sorted(WRITES))
def test_write_defaults_to_dry_run(world: World, tool: str) -> None:
    out = call(world, tool, {**WRITES[tool], "reason": "why"})
    assert out["ok"] is True
    assert out["result"]["applied"] is False
    assert last_apply(world)[1] is True


@pytest.mark.parametrize("tool", sorted(WRITES))
def test_write_applies_with_dry_run_false_as_agent(world: World, tool: str) -> None:
    out = call(world, tool, {**WRITES[tool], "reason": " why ", "dry_run": False})
    assert out["result"]["applied"] is True
    _, dry_run, actor, reason = last_apply(world)
    assert dry_run is False
    assert (actor.kind, actor.name, actor.session_id) == ("agent", "assistant", "sess-1")
    assert reason == "why"


def test_empty_session_id_is_none(world: World) -> None:
    world.session = ""
    call(world, "access_policy_remove", {"id": "p1", "reason": "r"})
    assert last_apply(world)[2].session_id is None


@pytest.mark.parametrize(
    ("tool", "args", "op"),
    [
        ("access_assign", WRITES["access_assign"], AssignMembership(member=ALICE_REF, parent=ROLE_REF)),
        ("access_remove", WRITES["access_remove"], RemoveMembership(member=ALICE_REF, parent=ROLE_REF)),
        (
            "access_set_attr",
            WRITES["access_set_attr"],
            SetAttr(entity=PROFILE_REF, name="sensitivity", value="private"),
        ),
        (
            "access_set_attr",
            {"entity": PROFILE, "name": "sensitivity", "unset": True},
            UnsetAttr(entity=PROFILE_REF, name="sensitivity"),
        ),
        ("access_policy_add", WRITES["access_policy_add"], AddPolicy(id="p1", text=POLICY, owner="admin")),
        ("access_policy_enable", {"id": "p1"}, SetPolicyEnabled(id="p1", enabled=True)),
        ("access_policy_disable", {"id": "p1"}, SetPolicyEnabled(id="p1", enabled=False)),
        ("access_policy_remove", {"id": "p1"}, RemovePolicy(id="p1")),
    ],
)
def test_write_builds_the_right_op(world: World, tool: str, args: dict[str, Any], op: object) -> None:
    call(world, tool, {**args, "reason": "r"})
    assert last_apply(world)[0].ops == (op,)


def test_set_attr_needs_value_unless_unset(world: World) -> None:
    out = call(world, "access_set_attr", {"entity": PROFILE, "name": "x", "reason": "r"})
    assert out["ok"] is False
    assert world.admin.calls == []


def test_app_register_parses_manifest(world: World) -> None:
    schema = 'namespace ExampleApp { action "feature.use"; }'
    manifest = {"v": 1, "app": "example-app", "namespace": "ExampleApp", "schema": schema}
    out = call(world, "access_app_register", {"manifest": manifest, "reason": "r"})
    assert out["ok"] is True
    assert last_apply(world)[0].ops[0].manifest.app == "example-app"
    bad = call(world, "access_app_register", {"manifest": {"v": 1}, "reason": "r"})
    assert bad["ok"] is False
    assert world.admin.calls == []


def test_read_tools_map_to_admin_calls(world: World) -> None:
    cases: list[tuple[str, dict[str, Any], str, object]] = [
        (
            "access_show",
            {"kind": "user", "id": "alice@example.com"},
            "show_entity",
            ("user", "alice@example.com"),
        ),
        ("access_show", {"kind": "policy", "id": "p1"}, "show_policy", "p1"),
        ("access_show", {"kind": "app", "id": "example-app"}, "show_app", "example-app"),
        ("access_list", {"kind": "board"}, "list_entities", "board"),
        ("access_list", {"kind": "policy"}, "list_policies", None),
        ("access_list", {"kind": "app"}, "list_apps", None),
        ("access_audit", {"who": "assistant"}, "audit", (None, "assistant")),
    ]
    for tool, args, name, payload in cases:
        out = call(world, tool, args)
        assert out["ok"] is True, out
        assert world.admin.calls[-1] == (name, payload)


def test_check_builds_request_and_unknown_groups(world: World) -> None:
    args = {
        "email": "Alice@Example.com",
        "action": 'Hermes::Action::"profile.view"',
        "resource": 'Hermes::Profile::"household"',
    }
    out = call(world, "access_check", args)
    assert out["result"] == {"allow": True, "policy_ids": ["p1"], "generation": 4, "errors": []}
    req = world.admin.calls[-1][1]
    assert req.email == "alice@example.com"
    assert req.groups is None
    call(world, "access_check", {**args, "groups": ["local:staff"]})
    assert world.admin.calls[-1][1].groups == frozenset({"local:staff"})


def test_check_bad_uid_is_an_error_not_a_traceback(world: World) -> None:
    out = call(world, "access_check", {"email": "a@example.com", "action": "nope", "resource": "nope"})
    assert out["ok"] is False
    assert "Traceback" not in out["error"]


def test_impact_maps_ops(world: World) -> None:
    ops = [
        {
            "op": "assign_membership",
            "member": {"type": "Hermes::User", "id": "bob@example.com"},
            "parent": {"type": "Hermes::Role", "id": "operator"},
        }
    ]
    out = call(world, "access_impact", {"ops": ops})
    assert out["result"]["changed"] is False
    assert out["result"]["evaluated"] == 3
    assert world.admin.calls[-1][1].ops[0].member.id == "bob@example.com"
    assert call(world, "access_impact", {"ops": [{"op": "remove_entity"}]})["ok"] is False


def test_handler_refuses_after_profile_removed_from_settings(world: World, tmp_path: Path) -> None:
    ctx = FakeCtx("assistant")
    register_tools(ctx, world.deps())
    world.settings = make_settings(tmp_path, ("household",))
    world.admin.calls.clear()
    out = json.loads(ctx.tools["access_list"]["handler"]({"kind": "role"}))
    assert out["ok"] is False
    assert "not enabled" in out["error"]
    assert world.admin.calls == []


def test_handler_maps_admin_errors_and_unexpected_to_json(world: World) -> None:
    def missing(_id: str) -> None:
        raise NotFoundError("no policy 'zz'")

    world.admin.show_policy = missing  # type: ignore[method-assign]
    out = call(world, "access_show", {"kind": "policy", "id": "zz"})
    assert out == {"ok": False, "error": "no policy 'zz'"}

    def broken(_id: str) -> None:
        raise RuntimeError("secret detail")

    world.admin.show_policy = broken  # type: ignore[method-assign]
    out = call(world, "access_show", {"kind": "policy", "id": "zz"})
    assert out["ok"] is False
    assert "secret detail" not in out["error"]


def test_unknown_arguments_are_rejected(world: World) -> None:
    out = call(world, "access_list", {"kind": "role", "bogus": 1})
    assert out["ok"] is False
