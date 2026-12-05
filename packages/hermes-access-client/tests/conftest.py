from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from hermes_access_client.domain.hermes_schema import HERMES_SCHEMA
from hermes_access_client.domain.snapshot import AppInfo, CedarEntity, PolicyText, Snapshot


def _uid(type_: str, id_: str) -> dict[str, str]:
    return {"type": type_, "id": id_}


def _entity(type_: str, id_: str, attrs: dict[str, object], *parents: tuple[str, str]) -> CedarEntity:
    return CedarEntity.model_validate(
        {"uid": _uid(type_, id_), "attrs": attrs, "parents": [_uid(t, i) for t, i in parents]}
    )


PROFILE_ATTRS = {"tier": "standard", "description": ""}


@pytest.fixture
def sample_entities() -> list[CedarEntity]:
    return [
        _entity(
            "Hermes::User",
            "alice@example.com",
            {"email": "alice@example.com", "attrs": ["team=ops"]},
            ("Hermes::Group", "local:family"),
        ),
        _entity("Hermes::User", "bob@example.com", {"email": "bob@example.com", "attrs": []}),
        _entity(
            "Hermes::Group", "local:family", {"kind": "local", "name": "family"}, ("Hermes::Role", "family")
        ),
        _entity("Hermes::Group", "guid-ops", {"kind": "entra", "name": "ops"}, ("Hermes::Role", "operator")),
        _entity("Hermes::Role", "family", {"description": "household members"}, ("Hermes::Role", "viewer")),
        _entity("Hermes::Role", "viewer", {"description": "read only"}),
        _entity("Hermes::Role", "operator", {"description": "runs boards"}),
        _entity("Hermes::Profile", "household", {**PROFILE_ATTRS, "risk": "none", "tags": ["home"]}),
        _entity("Hermes::Profile", "assistant", {**PROFILE_ATTRS, "risk": "host", "tags": ["work"]}),
        _entity("Hermes::Board", "ops", {"tags": ["ops"]}),
    ]


@pytest.fixture
def sample_policies() -> list[PolicyText]:
    texts = {
        "family-home": 'permit(principal in Hermes::Role::"family", '
        'action == Hermes::Action::"profile.view", '
        'resource is Hermes::Profile) when { resource.tags.contains("home") };',
        "viewer-chat": 'permit(principal in Hermes::Role::"viewer", '
        'action == Hermes::Action::"profile.chat.read", '
        "resource is Hermes::Profile);",
        "no-host-telegram": "forbid(principal, action, resource is Hermes::Profile) "
        'when { resource.risk == "host" && context.client == "telegram" };',
        "ops-boards": 'permit(principal in Hermes::Role::"operator", action == Hermes::Action::"board.act", '
        "resource is Hermes::Board);",
        "ops-team-host": 'permit(principal, action == Hermes::Action::"profile.chat.read", '
        'resource is Hermes::Profile) when { principal.attrs.contains("team=ops") };',
    }
    return [PolicyText(id=k, text=v) for k, v in texts.items()]


EXAMPLE_APP_SCHEMA = """
namespace ExampleApp {
  entity Doc { owner: String };
  action "doc.read" appliesTo { principal: [Hermes::User], resource: [Doc], context: Hermes::Context };
}
"""


def _make_snapshot(
    entities: list[CedarEntity],
    policies: list[PolicyText],
    *,
    generation: int = 1,
    roles_index: dict[str, tuple[str, ...]] | None = None,
    group_roles: dict[str, tuple[str, ...]] | None = None,
) -> Snapshot:
    return Snapshot(
        generation=generation,
        published_at=datetime(2026, 1, 1, tzinfo=UTC),
        schema=HERMES_SCHEMA + EXAMPLE_APP_SCHEMA,
        policies=tuple(policies),
        entities=tuple(entities),
        roles_index=roles_index or {},
        group_roles=group_roles or {},
        apps=(AppInfo(name="example-app", namespace="ExampleApp"),),
    )


@pytest.fixture
def snapshot(sample_entities: list[CedarEntity], sample_policies: list[PolicyText]) -> Snapshot:
    return _make_snapshot(
        sample_entities,
        sample_policies,
        roles_index={"alice@example.com": ("family", "viewer"), "bob@example.com": ()},
        group_roles={"guid-ops": ("operator",), "local:family": ("family", "viewer")},
    )


MakeSnapshot = Callable[..., Snapshot]


@pytest.fixture
def make_snapshot() -> MakeSnapshot:
    return _make_snapshot
