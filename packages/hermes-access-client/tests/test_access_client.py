"""``AccessClient`` services against in-memory fakes and the real Cedar engine."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from hermes_access_client.adapters.cedar_engine import CedarEngine
from hermes_access_client.adapters.memory import FakeClock, FakePolicyEngine, MemorySnapshotSource
from hermes_access_client.domain.decision import Request
from hermes_access_client.domain.errors import ForbiddenEntityError
from hermes_access_client.domain.refs import ActionRef, Entity, EntityRef
from hermes_access_client.domain.snapshot import CedarEntity, PolicyText, Snapshot
from hermes_access_client.services.access_client import AccessClient

MakeSnapshot = Callable[..., Snapshot]
VIEW = ActionRef("Hermes", "profile.view")
CHAT_READ = ActionRef("Hermes", "profile.chat.read")
HOUSEHOLD = EntityRef("Hermes::Profile", "household")
ASSISTANT = EntityRef("Hermes::Profile", "assistant")
NO_GROUPS: frozenset[str] = frozenset()
ALICE_VIEWS_HOUSEHOLD = ("alice@example.com", "profile.view", "household")


def _req(  # noqa: PLR0913 - test builder mirrors Request
    principal: str = "alice@example.com",
    action: ActionRef = VIEW,
    resource: EntityRef = HOUSEHOLD,
    *,
    groups: frozenset[str] | None = NO_GROUPS,
    client: str = "web",
    extra: tuple[Entity, ...] = (),
) -> Request:
    return Request(
        principal=principal,
        groups=groups,
        action=action,
        resource=resource,
        context={"client": client},
        extra_entities=extra,
    )


def _client(
    source: MemorySnapshotSource, engine: CedarEngine | FakePolicyEngine | None = None
) -> AccessClient:
    return AccessClient(app="example-app", source=source, engine=engine or CedarEngine(), clock=FakeClock())


@pytest.fixture
def source(snapshot: Snapshot) -> MemorySnapshotSource:
    src = MemorySnapshotSource()
    src.publish(snapshot)
    return src


@pytest.fixture
def client(source: MemorySnapshotSource) -> AccessClient:
    return _client(source)


def test_roles_of_unions_direct_and_group_roles(client: AccessClient) -> None:
    assert client.roles_of("Alice@Example.com", ["guid-ops"]) == {"family", "viewer", "operator"}
    assert client.has_role("alice@example.com", None, "family")
    assert not client.has_role("alice@example.com", None, "operator")


def test_roles_of_unknown_group_adds_none_and_unknown_user_is_empty(client: AccessClient) -> None:
    assert client.roles_of("bob@example.com", ["guid-nope"]) == frozenset()
    assert client.roles_of("carol@example.com", None) == frozenset()


def test_permit_and_forbid_beats_permit(client: AccessClient) -> None:
    assert client.is_authorized(_req()).allow
    assert client.is_authorized(_req(action=CHAT_READ, resource=ASSISTANT, client="web")).allow
    denied = client.is_authorized(_req(action=CHAT_READ, resource=ASSISTANT, client="telegram"))
    assert not denied.allow
    assert denied.reasons == ("no-host-telegram",)


def test_context_carries_client_and_app(source: MemorySnapshotSource) -> None:
    seen: list[Request] = []

    class Recording(FakePolicyEngine):
        def decide(self, compiled, requests):  # type: ignore[no-untyped-def]
            seen.extend(requests)
            return super().decide(compiled, requests)

    ac = _client(source, Recording(allow={ALICE_VIEWS_HOUSEHOLD}))
    ac.is_authorized(
        Request(principal="Alice@example.com", groups=NO_GROUPS, action=VIEW, resource=HOUSEHOLD)
    )
    assert dict(seen[0].context) == {"app": "example-app", "client": "unknown"}
    assert seen[0].principal == "alice@example.com"


def test_unknown_principal_denied(client: AccessClient) -> None:
    decision = client.is_authorized(_req(principal="carol@example.com"))
    assert not decision.allow
    assert decision.reasons == ("unknown-principal",)


def test_no_snapshot_denies_everything() -> None:
    ac = _client(MemorySnapshotSource())
    assert not ac.is_authorized(_req()).allow
    assert ac.allowed("alice@example.com", NO_GROUPS, VIEW, "Hermes::Profile") == frozenset()
    assert ac.generation is None
    assert ac.health().generation is None


def test_groups_unknown_denied_only_when_a_forbid_mentions_groups(
    make_snapshot: MakeSnapshot, sample_entities: list[CedarEntity], sample_policies: list[PolicyText]
) -> None:
    forbid = PolicyText(
        id="no-contractors",
        text='forbid(principal in Hermes::Group::"local:contractors", action, resource);',
    )
    src = MemorySnapshotSource()
    ac = _client(src)
    src.publish(make_snapshot(sample_entities, sample_policies))
    assert ac.is_authorized(
        _req(action=CHAT_READ, resource=ASSISTANT, groups=None)
    ).allow  # no forbid mentions a group
    src.publish(make_snapshot(sample_entities, [*sample_policies, forbid], generation=2))
    unknown = ac.is_authorized(_req(action=CHAT_READ, resource=ASSISTANT, groups=None))
    assert not unknown.allow
    assert unknown.reasons == ("groups-unknown",)
    assert ac.is_authorized(
        _req(action=CHAT_READ, resource=ASSISTANT, groups=NO_GROUPS)
    ).allow  # known and empty is not unknown


def test_extra_entities_of_other_namespaces_are_refused(client: AccessClient) -> None:
    for bad in (EntityRef("Hermes::User", "alice@example.com"), EntityRef("Hermes::Profile", "x")):
        with pytest.raises(ForbiddenEntityError):
            client.is_authorized(_req(extra=(Entity(ref=bad),)))
    escalate = Entity(
        ref=EntityRef("ExampleApp::Doc", "d1"), parents=(EntityRef("Hermes::Role", "operator"),)
    )
    with pytest.raises(ForbiddenEntityError):
        client.is_authorized(_req(extra=(escalate,)))


def test_extra_entities_of_the_app_namespace_are_accepted(client: AccessClient) -> None:
    doc = Entity(ref=EntityRef("ExampleApp::Doc", "d1"), attrs={"owner": "alice@example.com"})
    assert client.is_authorized(_req(extra=(doc,))).allow


def test_revocation_on_the_next_check_after_a_generation_change(
    make_snapshot: MakeSnapshot,
    source: MemorySnapshotSource,
    client: AccessClient,
    sample_entities: list[CedarEntity],
    sample_policies: list[PolicyText],
) -> None:
    assert client.is_authorized(_req()).allow
    assert client.generation == 1
    kept = [p for p in sample_policies if p.id != "family-home"]
    source.publish(make_snapshot(sample_entities, kept, generation=2))
    after = client.is_authorized(_req())
    assert not after.allow
    assert after.generation == 2
    assert client.generation == 2


def test_cache_hit_skips_the_engine_and_new_generation_clears(
    source: MemorySnapshotSource, snapshot: Snapshot
) -> None:
    engine = FakePolicyEngine(allow={ALICE_VIEWS_HOUSEHOLD})
    ac = _client(source, engine)
    assert ac.is_authorized(_req()).allow
    assert ac.is_authorized(_req()).allow
    assert (engine.load_calls, engine.decide_calls) == (1, 1)
    source.publish(snapshot.model_copy(update={"generation": 2}))
    assert ac.is_authorized(_req()).allow
    assert (engine.load_calls, engine.decide_calls) == (2, 2)


def test_allowed_lists_ids_and_is_memoised(source: MemorySnapshotSource, snapshot: Snapshot) -> None:
    engine = FakePolicyEngine(allow={ALICE_VIEWS_HOUSEHOLD})
    ac = _client(source, engine)
    assert ac.allowed("Alice@example.com", ["x"], VIEW, "Hermes::Profile") == {"household"}
    assert ac.allowed("alice@example.com", ["x"], VIEW, "Hermes::Profile") == {"household"}
    assert engine.decide_calls == 1
    assert ac.allowed("alice@example.com", ["y"], VIEW, "Hermes::Profile") == {"household"}
    assert engine.decide_calls == 2
    source.publish(snapshot.model_copy(update={"generation": 2}))
    ac.allowed("alice@example.com", ["x"], VIEW, "Hermes::Profile")
    assert engine.decide_calls == 3


def test_allowed_with_real_engine(client: AccessClient) -> None:
    assert client.allowed("alice@example.com", NO_GROUPS, VIEW, "Hermes::Profile") == {"household"}
    assert client.allowed("carol@example.com", NO_GROUPS, VIEW, "Hermes::Profile") == frozenset()


def test_uncompilable_generation_denies_and_reports(source: MemorySnapshotSource, snapshot: Snapshot) -> None:
    broken = (PolicyText(id="broken", text="permit(principal"),)
    ac = _client(source)
    assert ac.is_authorized(_req()).allow
    source.publish(snapshot.model_copy(update={"generation": 2, "policies": broken}))
    assert not ac.is_authorized(_req()).allow
    assert ac.health().last_error is not None
