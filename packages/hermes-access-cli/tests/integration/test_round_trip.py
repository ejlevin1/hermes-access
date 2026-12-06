"""End to end on a tmp config: CLI -> admin -> store -> snapshot file -> client, real composition roots."""

from __future__ import annotations

import json
import stat
from dataclasses import dataclass
from pathlib import Path

import pytest
import yaml
from hermes_access_cli.cli.main import app
from hermes_access_client.app import from_config
from hermes_access_client.domain.decision import Request
from hermes_access_client.domain.refs import ActionRef, EntityRef
from hermes_access_client.services.access_client import AccessClient
from typer.testing import CliRunner, Result

pytestmark = pytest.mark.adapter

CHAT_WRITE = ActionRef("Hermes", "profile.chat.write")
FAMILY_CHAT = (
    'permit(principal in Hermes::Role::"family", action == Hermes::Action::"profile.chat.write", '
    'resource == Hermes::Profile::"household");'
)
MANIFEST_SCHEMA = (
    "namespace ExampleApp {\n"
    '  action "feature.use" appliesTo { principal: [Hermes::User], resource: [Hermes::Profile],'
    " context: Hermes::Context };\n}\n"
)
MANIFEST_POLICY = (
    'permit(principal, action == ExampleApp::Action::"feature.use", resource is Hermes::Profile);'
)


@dataclass(frozen=True)
class Env:
    """A tmp config, a tmp Hermes-like home and a runner bound to them."""

    root: Path
    config: Path

    @property
    def snapshot(self) -> Path:
        return self.config.parent / "access-snapshot.json"

    def run(self, *args: str, ok: bool = True) -> Result:
        result = CliRunner().invoke(app, ["--config", str(self.config), *args])
        if ok:
            assert result.exit_code == 0, result.output
        return result

    def client(self) -> AccessClient:
        return from_config(self.config, app="cli")


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Env:
    monkeypatch.delenv("HERMES_ACCESS_CONFIG", raising=False)
    monkeypatch.setenv("HERMES_REAL_HOME", str(tmp_path / "real-home"))
    for sub in ("profiles/assistant", "profiles/household", "kanban/boards/main"):
        (tmp_path / "hermes" / sub).mkdir(parents=True)
    config = tmp_path / "etc" / "hermes-access-control.yaml"
    result = CliRunner().invoke(app, ["config", "init", "--config", str(config)])
    assert result.exit_code == 0, result.output
    data = yaml.safe_load(config.read_text())
    data["inventory"]["hermes_home"] = "../hermes"
    config.write_text(json.dumps(data))
    return Env(root=tmp_path, config=config)


def _allows(client: AccessClient, email: str) -> frozenset[str]:
    return client.allowed(email, frozenset(), CHAT_WRITE, "Hermes::Profile")


def _generation(env: Env) -> int:
    return int(
        json.loads(
            env.run(
                "check", "bob@example.com", "profile.view", "profile:assistant", "--format", "json"
            ).stdout
        )["generation"]
    )


def test_full_round_trip(env: Env) -> None:
    sync = env.run("sync")
    assert 'Hermes::Profile::"household"' in sync.output
    assert 'Hermes::Board::"main"' in sync.output
    after_sync = _generation(env)

    env.run("user", "assign", "alice@example.com", "--role", "family", "--reason", "household member")
    after_assign = _generation(env)
    assert after_assign > after_sync

    dry = env.run("policy", "add", "family-chat", "--text", FAMILY_CHAT, "--dry-run")
    assert "1 gained" in dry.output
    assert 'alice@example.com Hermes::Action::"profile.chat.write" Hermes::Profile::"household"' in dry.output
    assert "nothing written" in dry.output
    assert _generation(env) == after_assign
    assert env.run("policy", "list").output.count("family-chat") == 0

    applied = env.run("policy", "add", "family-chat", "--text", FAMILY_CHAT, "--reason", "family chat")
    assert "applied" in applied.output
    assert _generation(env) > after_assign

    allow = json.loads(
        env.run(
            "check", "alice@example.com", "profile.chat.write", "profile:household", "--format", "json"
        ).stdout
    )
    assert allow["allow"] is True
    assert allow["policy_ids"] == ["family-chat"]
    deny = json.loads(
        env.run(
            "check", "bob@example.com", "profile.chat.write", "profile:household", "--format", "json"
        ).stdout
    )
    assert deny["allow"] is False
    assert deny["policy_ids"] == []

    rows = json.loads(env.run("audit", "--format", "json").stdout)
    by_reason = {row["reason"]: row for row in rows}
    assert by_reason["family chat"]["actor"]["kind"] == "cli"
    assert by_reason["family chat"]["actor"]["name"]
    assert by_reason["family chat"]["outcome"] == "applied"
    assert by_reason["household member"]["outcome"] == "applied"

    assert stat.S_IMODE(env.snapshot.stat().st_mode) == 0o600
    published = json.loads(env.snapshot.read_text())
    assert published["generation"] == allow["generation"]
    assert published["roles_index"]["alice@example.com"] == ["family"]

    client = env.client()
    assert client.generation == allow["generation"]
    assert client.roles_of("alice@example.com", None) == frozenset({"family"})
    assert client.has_role("alice@example.com", None, "family")
    assert not client.roles_of("bob@example.com", None)
    assert _allows(client, "alice@example.com") == frozenset({"household"})
    assert _allows(client, "bob@example.com") == frozenset()

    env.run("user", "remove", "alice@example.com", "--role", "family", "--reason", "moved out")
    assert _allows(client, "alice@example.com") == frozenset()
    assert not client.has_role("alice@example.com", None, "family")
    assert client.generation == _generation(env)


def test_client_check_matches_cli_check(env: Env) -> None:
    env.run("sync")
    env.run("user", "assign", "alice@example.com", "--role", "family")
    env.run("policy", "add", "family-chat", "--text", FAMILY_CHAT)
    client = env.client()
    request = Request(
        principal="alice@example.com",
        groups=frozenset(),
        action=CHAT_WRITE,
        resource=EntityRef("Hermes::Profile", "household"),
        context={},
    )
    decision = client.is_authorized(request)
    assert decision.allow is True
    assert decision.reasons == ("family-chat",)


def _manifest(
    tmp_path: Path,
    *,
    schema: str = MANIFEST_SCHEMA,
    policy: str = MANIFEST_POLICY,
    expect: str = "allow",
    name: str = "manifest.json",
) -> Path:
    path = tmp_path / name
    path.write_text(
        json.dumps(
            {
                "v": 1,
                "app": "example-app",
                "namespace": "ExampleApp",
                "schema": schema,
                "default_policies": [{"id": "example-feature", "text": policy}],
                "tests": [
                    {
                        "name": "anyone can use the feature",
                        "principal": "alice@example.com",
                        "groups": ["local:family"],
                        "action": 'ExampleApp::Action::"feature.use"',
                        "resource": 'Hermes::Profile::"assistant"',
                        "context": {},
                        "expect": expect,
                    }
                ],
            }
        )
    )
    return path


def test_manifest_offline_passes(env: Env) -> None:
    path = _manifest(env.root)
    result = CliRunner().invoke(app, ["validate", "manifest", "--offline", str(path)])
    assert result.exit_code == 0, result.output


@pytest.mark.parametrize(
    ("variant", "message"),
    [
        ("foreign-namespace", "namespace"),
        ("unknown-attribute", "nonexistent"),
        ("failing-test", "anyone can use the feature"),
    ],
)
def test_manifest_offline_failures_exit_1_with_message(env: Env, variant: str, message: str) -> None:
    kwargs: dict[str, str] = {}
    if variant == "foreign-namespace":
        kwargs["schema"] = MANIFEST_SCHEMA.replace("ExampleApp", "OtherApp")
    elif variant == "unknown-attribute":
        kwargs["policy"] = MANIFEST_POLICY.replace(
            "resource is Hermes::Profile);",
            'resource is Hermes::Profile) when { resource.nonexistent == "x" };',
        )
    else:
        kwargs["expect"] = "deny"
    path = _manifest(env.root, **kwargs)
    result = CliRunner().invoke(app, ["validate", "manifest", "--offline", str(path)])
    assert result.exit_code == 1, result.output
    assert message in result.output


def _check(env: Env, email: str) -> bool:
    out = env.run("check", email, "profile.view", "profile:household", "--format", "json").stdout
    return bool(json.loads(out)["allow"])


def test_defaults_provision_grant_disable_round_trip(env: Env) -> None:
    env.run("sync")
    env.run("user", "assign", "seed@example.com", "--role", "family", "--reason", "creates the role")
    env.run("defaults", "set", "family", "--reason", "new users are family")
    assert env.run("defaults", "show").stdout.strip() == "family"
    env.run(
        "grant", "add", "--principal", "role:family", "--action", "profile.view",
        "--profile", "household", "--id", "family-view", "--reason", "family sees household",
    )  # fmt: skip

    env.run("user", "provision", "alice@example.com", "--name", "Alice", "--reason", "first visit")
    assert _check(env, "alice@example.com") is True
    assert _check(env, "bob@example.com") is False

    env.run("user", "state", "alice@example.com", "disabled", "--reason", "left the household")
    assert _check(env, "alice@example.com") is False
    published = json.loads(env.snapshot.read_text())
    assert "alice@example.com" not in published["roles_index"]

    env.run("user", "state", "alice@example.com", "active", "--reason", "back")
    assert _check(env, "alice@example.com") is True


def test_validate_api_on_a_tmp_config(env: Env) -> None:
    api = env.config.parent / "hermes-access-api.yaml"
    api.write_text("v: 1\nenabled: false\n")
    api.chmod(0o600)
    assert env.run("config", "validate-api").stdout.strip() == "ok"
