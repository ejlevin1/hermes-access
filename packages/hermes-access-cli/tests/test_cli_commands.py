"""Wiring of every command group with an in-memory ``AdminApi`` (CliRunner)."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

import pytest
from hermes_access_admin.domain.changes import (
    AddPolicy,
    AssignMembership,
    RegisterApp,
    RemoveApp,
    RemoveMembership,
    RemovePolicy,
    SetAttr,
    SetPolicyEnabled,
    UnsetAttr,
)
from hermes_access_cli.adapters.memory import MOMENT, AppliedChange, InMemoryAdmin
from hermes_access_cli.cli.main import app
from hermes_access_cli.domain.runtime import Runtime
from typer.testing import CliRunner, Result


class Runner(Protocol):
    def __call__(self, *args: str) -> Result: ...


@pytest.fixture
def run(runtime: Runtime) -> Runner:
    def invoke(*args: str) -> Result:
        return CliRunner().invoke(app, list(args), obj=runtime)

    return invoke


def only_apply(admin: InMemoryAdmin) -> AppliedChange:
    assert len(admin.applies) == 1
    return admin.applies[0]


@pytest.mark.parametrize(
    "group", ["config", "user", "group", "role", "profile", "board", "policy", "app", "validate"]
)
def test_group_help(run: Runner, group: str) -> None:
    result = run(group, "--help")
    assert result.exit_code == 0
    assert "Usage" in result.output


def test_no_args_prints_help(run: Runner) -> None:
    assert "Commands" in run().output


@pytest.mark.parametrize("kind", ["user", "group", "role", "profile", "board"])
def test_list_and_show(run: Runner, admin: InMemoryAdmin, kind: str) -> None:
    assert run(kind, "list").exit_code == 0
    shown = run(kind, "show", "Alice@Example.com")
    assert shown.exit_code == 0
    assert admin.calls[0] == f"list_entities:{kind}"
    assert admin.calls[1].startswith(f"show_entity:{kind}:")
    assert "alice@example.com" in shown.output


def test_list_json_shape(run: Runner) -> None:
    data = json.loads(run("user", "list", "--format", "json").output)
    assert data[0]["ref"] == {"type": "Hermes::User", "id": "alice@example.com"}


def test_user_assign_and_remove(run: Runner, admin: InMemoryAdmin) -> None:
    args = (
        "user",
        "assign",
        "Alice@example.com",
        "--role",
        "editor",
        "--group",
        "local:team",
        "--reason",
        "r",
    )
    assert run(*args).exit_code == 0
    done = only_apply(admin)
    ops = done.change.ops
    assert all(isinstance(o, AssignMembership) for o in ops)
    assert len(ops) == 2
    first = ops[0]
    assert isinstance(first, AssignMembership)
    assert first.member.id == "alice@example.com"
    assert (done.dry_run, done.actor.kind, done.actor.name, done.reason) == (False, "cli", "op", "r")
    admin.applies.clear()
    assert run("role", "remove", "editor", "--role", "viewer").exit_code == 0
    assert isinstance(only_apply(admin).change.ops[0], RemoveMembership)


def test_assign_without_target_is_usage_error(run: Runner, admin: InMemoryAdmin) -> None:
    result = run("user", "assign", "alice@example.com")
    assert result.exit_code == 2
    assert "error:" in result.output
    assert not admin.calls


def test_profile_attrs(run: Runner, admin: InMemoryAdmin) -> None:
    assert run("profile", "set-attr", "assistant", "shared", "true").exit_code == 0
    op = only_apply(admin).change.ops[0]
    assert isinstance(op, SetAttr)
    assert (op.name, op.value) == ("shared", True)
    admin.applies.clear()
    assert run("board", "unset-attr", "ops", "owner").exit_code == 0
    assert isinstance(only_apply(admin).change.ops[0], UnsetAttr)


def test_policy_commands(run: Runner, admin: InMemoryAdmin) -> None:
    assert "p1" in run("policy", "list").output
    assert "disabled" in run("policy", "show", "p1").output
    assert run("policy", "add", "p2", "--text", "permit(principal, action, resource);").exit_code == 0
    assert isinstance(only_apply(admin).change.ops[0], AddPolicy)
    for verb, expected in (("enable", True), ("disable", False)):
        admin.applies.clear()
        assert run("policy", verb, "p1").exit_code == 0
        op = only_apply(admin).change.ops[0]
        assert isinstance(op, SetPolicyEnabled)
        assert op.enabled is expected
    admin.applies.clear()
    assert run("policy", "remove", "p1").exit_code == 0
    assert isinstance(only_apply(admin).change.ops[0], RemovePolicy)


def test_policy_add_from_file(run: Runner, admin: InMemoryAdmin, tmp_path: Path) -> None:
    source = tmp_path / "p.cedar"
    source.write_text("forbid(principal, action, resource);\n")
    assert run("policy", "add", "p3", "--file", str(source), "--owner", "example-app").exit_code == 0
    op = only_apply(admin).change.ops[0]
    assert isinstance(op, AddPolicy)
    assert (op.text, op.owner) == ("forbid(principal, action, resource);", "example-app")


def test_policy_add_needs_exactly_one_source(run: Runner) -> None:
    assert run("policy", "add", "p2").exit_code == 2


def test_policy_test_exit_code(run: Runner, admin: InMemoryAdmin) -> None:
    assert run("policy", "test", "--id", "p1").exit_code == 0
    assert admin.test_ids == ["p1"]
    admin.healthy = False
    assert run("policy", "test").exit_code == 1


@pytest.mark.parametrize(
    "args",
    [
        ("user", "assign", "alice@example.com", "--role", "editor"),
        ("policy", "add", "p2", "--text", "permit(principal, action, resource);"),
        ("policy", "enable", "p1"),
        ("policy", "remove", "p1"),
        ("profile", "set-attr", "assistant", "shared", "true"),
        ("app", "remove", "example-app"),
    ],
)
def test_dry_run_never_writes(run: Runner, admin: InMemoryAdmin, args: tuple[str, ...]) -> None:
    result = run(*args, "--dry-run")
    assert result.exit_code == 0
    assert only_apply(admin).dry_run is True
    assert not admin.written()
    assert "alice@example.com" in result.output
    assert "dry run" in result.output
    assert "policy tests: 1/1 passed" in result.output


def test_failed_tests_exit_1(run: Runner, admin: InMemoryAdmin) -> None:
    admin.healthy = False
    result = run("policy", "remove", "p1")
    assert result.exit_code == 1
    assert "rejected" in result.output


EXAMPLE_MANIFEST: dict[str, object] = {
    "v": 1,
    "app": "example-app",
    "namespace": "ExampleApp",
    "schema": "namespace ExampleApp { }",
    "default_policies": [],
    "tests": [],
}


def test_app_commands(run: Runner, admin: InMemoryAdmin, tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(EXAMPLE_MANIFEST))
    assert "example-app" in run("app", "list").output
    assert "ExampleApp" in run("app", "show", "example-app").output
    assert run("app", "register", str(manifest), "--dry-run").exit_code == 0
    assert isinstance(only_apply(admin).change.ops[0], RegisterApp)
    admin.applies.clear()
    assert run("app", "remove", "example-app").exit_code == 0
    assert isinstance(only_apply(admin).change.ops[0], RemoveApp)


def test_app_register_bad_manifest_is_error(run: Runner, admin: InMemoryAdmin, tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.json"
    manifest.write_text('{"v": 1}')
    result = run("app", "register", str(manifest))
    assert result.exit_code == 1
    assert "Traceback" not in result.output
    assert not admin.applies


def test_check_denied_is_not_an_error(run: Runner, admin: InMemoryAdmin) -> None:
    args = (
        "check",
        "Alice@example.com",
        "profile.view",
        "profile:assistant",
        "--group",
        "g1",
        "--ctx",
        "k=v",
    )
    result = run(*args)
    assert result.exit_code == 0
    assert result.output.splitlines()[0] == "deny"
    assert "forbid-guests" in result.output
    req = admin.checked[0]
    assert req.email == "alice@example.com"
    assert req.groups == frozenset({"g1"})
    assert req.context == {"client": "cli", "app": "hermes-access", "k": "v"}
    assert str(req.action) == 'Hermes::Action::"profile.view"'


def test_check_groups_unknown_and_json(run: Runner, admin: InMemoryAdmin) -> None:
    args = ("check", "a@example.com", 'Hermes::Action::"profile.view"', 'Hermes::Profile::"assistant"')
    out = run(*args, "--groups-unknown", "--format", "json")
    assert json.loads(out.output) == {
        "allow": False,
        "policy_ids": ["forbid-guests"],
        "generation": 5,
        "errors": [],
    }
    assert admin.checked[0].groups is None


def test_check_bad_input_is_usage_error(run: Runner) -> None:
    assert run("check", "a@example.com", "profile.view", "nonsense").exit_code == 2
    assert run("check", "a@example.com", "profile.view", "profile:x", "--ctx", "oops").exit_code == 2


def test_simple_commands(run: Runner, admin: InMemoryAdmin) -> None:
    assert "1 added" in run("sync").output
    assert "published generation 7" in run("publish").output
    assert json.loads(run("publish", "--format", "json").output)["generation"] == 7
    assert run("doctor").exit_code == 0
    admin.healthy = False
    assert run("doctor").exit_code == 1


def test_audit_since_who_and_json(run: Runner, admin: InMemoryAdmin) -> None:
    result = run("audit", "--since", "7d", "--who", "op", "--format", "json")
    assert result.exit_code == 0
    assert json.loads(result.output)[0]["actor"]["name"] == "op"
    since, who = admin.audits[0]
    assert since == datetime(2026, 1, 3, 12, 0, tzinfo=UTC)
    assert since is not None
    assert (MOMENT - since).days == 7
    assert who == "op"
    assert run("audit", "--since", "soon").exit_code == 2


def test_impact_change_file(run: Runner, admin: InMemoryAdmin, tmp_path: Path) -> None:
    change = tmp_path / "change.yaml"
    change.write_text(
        "ops:\n  - op: assign_membership\n    member: {type: 'Hermes::User', id: alice@example.com}\n"
        "    parent: {type: 'Hermes::Role', id: editor}\n"
    )
    assert run("impact", str(change)).exit_code == 0
    assert isinstance(admin.impacted[0].ops[0], AssignMembership)
    change.write_text("ops: [{op: nonsense}]")
    assert run("impact", str(change)).exit_code == 2
    assert run("impact", str(tmp_path / "missing.json")).exit_code == 2


def test_version_command(run: Runner) -> None:
    assert run("version").output.startswith("hermes-access ")
