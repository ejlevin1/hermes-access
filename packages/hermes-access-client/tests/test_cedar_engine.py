"""Adapter tests of the real ``CedarEngine`` (cedarpy 4.12)."""

from __future__ import annotations

import pytest
from hermes_access_client.adapters.cedar_engine import CedarEngine
from hermes_access_client.domain.decision import Request
from hermes_access_client.domain.engine import CompiledPolicies
from hermes_access_client.domain.errors import PolicyCompileError
from hermes_access_client.domain.hermes_schema import HERMES_SCHEMA, merged_schema
from hermes_access_client.domain.refs import ActionRef, Entity, EntityRef
from hermes_access_client.domain.snapshot import CedarEntity, PolicyText

pytestmark = pytest.mark.adapter

VIEW = ActionRef("Hermes", "profile.view")
CHAT_READ = ActionRef("Hermes", "profile.chat.read")
BOARD_ACT = ActionRef("Hermes", "board.act")
HOUSEHOLD = EntityRef("Hermes::Profile", "household")
ASSISTANT = EntityRef("Hermes::Profile", "assistant")
OPS_BOARD = EntityRef("Hermes::Board", "ops")
WEB = {"client": "web", "app": "example-app"}


def _req(  # noqa: PLR0913 - test builder mirrors Request
    principal: str,
    action: ActionRef,
    resource: EntityRef,
    *,
    groups: frozenset[str] | None = frozenset(),
    context: dict[str, str] | None = None,
    extra: tuple[Entity, ...] = (),
) -> Request:
    return Request(
        principal=principal,
        groups=groups,
        action=action,
        resource=resource,
        context=WEB if context is None else context,
        extra_entities=extra,
    )


@pytest.fixture
def engine() -> CedarEngine:
    return CedarEngine()


@pytest.fixture
def compiled(
    engine: CedarEngine, sample_policies: list[PolicyText], sample_entities: list[CedarEntity]
) -> CompiledPolicies:
    return engine.load(sample_policies, HERMES_SCHEMA, sample_entities, generation=7)


def test_load_records_ids_and_generation(
    compiled: CompiledPolicies, sample_policies: list[PolicyText]
) -> None:
    assert compiled.generation == 7
    assert compiled.policy_ids == tuple(p.id for p in sample_policies)


def test_permit_via_group_in_role_with_set_contains(engine: CedarEngine, compiled: CompiledPolicies) -> None:
    [decision] = engine.decide(compiled, [_req("alice@example.com", VIEW, HOUSEHOLD)])
    assert decision.allow
    assert decision.reasons == ("family-home",)
    assert decision.generation == 7
    assert decision.errors == ()


def test_default_deny_has_no_reasons(engine: CedarEngine, compiled: CompiledPolicies) -> None:
    [decision] = engine.decide(compiled, [_req("bob@example.com", VIEW, HOUSEHOLD)])
    assert not decision.allow
    assert decision.reasons == ()


def test_forbid_beats_permit(engine: CedarEngine, compiled: CompiledPolicies) -> None:
    telegram = {"client": "telegram", "app": "example-app"}
    allowed, denied = engine.decide(
        compiled,
        [
            _req("alice@example.com", CHAT_READ, ASSISTANT),
            _req("alice@example.com", CHAT_READ, ASSISTANT, context=telegram),
        ],
    )
    assert allowed.allow
    assert set(allowed.reasons) == {"viewer-chat", "ops-team-host"}
    assert not denied.allow
    assert denied.reasons == ("no-host-telegram",)


def test_unknown_groups_drop_group_parents(engine: CedarEngine, compiled: CompiledPolicies) -> None:
    [decision] = engine.decide(compiled, [_req("alice@example.com", VIEW, HOUSEHOLD, groups=None)])
    assert not decision.allow


def test_request_groups_add_parents_and_email_is_case_insensitive(
    engine: CedarEngine, compiled: CompiledPolicies
) -> None:
    with_group, without = engine.decide(
        compiled,
        [
            _req("Bob@Example.com", BOARD_ACT, OPS_BOARD, groups=frozenset({"guid-ops"})),
            _req("bob@example.com", BOARD_ACT, OPS_BOARD),
        ],
    )
    assert with_group.allow
    assert with_group.reasons == ("ops-boards",)
    assert not without.allow


def test_unknown_user_is_denied_without_error(engine: CedarEngine, compiled: CompiledPolicies) -> None:
    [decision] = engine.decide(compiled, [_req("carol@example.com", VIEW, HOUSEHOLD)])
    assert not decision.allow
    assert decision.errors == ()


def test_order_is_preserved_across_batches(engine: CedarEngine, compiled: CompiledPolicies) -> None:
    reqs = [
        _req("alice@example.com", VIEW, HOUSEHOLD),
        _req("bob@example.com", VIEW, HOUSEHOLD),
        _req("alice@example.com", VIEW, ASSISTANT),
        _req("bob@example.com", BOARD_ACT, OPS_BOARD, groups=frozenset({"guid-ops"})),
    ]
    assert [d.allow for d in engine.decide(compiled, reqs)] == [True, False, False, True]


def test_invalid_context_is_denied_with_errors(engine: CedarEngine, compiled: CompiledPolicies) -> None:
    [decision] = engine.decide(
        compiled, [_req("alice@example.com", VIEW, HOUSEHOLD, context={"client": "web"})]
    )
    assert not decision.allow
    assert decision.errors


def test_extra_entities_of_app_namespace(engine: CedarEngine, sample_entities: list[CedarEntity]) -> None:
    fragment = (
        "namespace ExampleApp { entity Feature { level: Long }; "
        'action "feature.use" in [Hermes::Action::"profile.view"] '
        "appliesTo { principal: [Hermes::User], resource: [Feature], context: Hermes::Context }; }"
    )
    policy = PolicyText(
        id="low-features",
        text='permit(principal, action in Hermes::Action::"profile.view", resource is ExampleApp::Feature) '
        "when { resource.level < 3 };",
    )
    compiled = engine.load([policy], merged_schema((fragment,)), sample_entities)
    use = ActionRef("ExampleApp", "feature.use")
    feature = EntityRef("ExampleApp::Feature", "f")
    low, high = (
        _req("bob@example.com", use, feature, extra=(Entity(ref=feature, attrs={"level": level}),))
        for level in (1, 5)
    )
    decisions = engine.decide(compiled, [low, high])
    assert [d.allow for d in decisions] == [True, False]
    assert decisions[0].reasons == ("low-features",)


def test_invalid_extra_entity_denies_with_error(engine: CedarEngine, compiled: CompiledPolicies) -> None:
    bad = Entity(ref=EntityRef("Hermes::Profile", "x"), attrs={"tier": 1})
    [decision] = engine.decide(compiled, [_req("alice@example.com", VIEW, HOUSEHOLD, extra=(bad,))])
    assert not decision.allow
    assert decision.errors


@pytest.mark.parametrize(
    ("policies", "match"),
    [
        ([PolicyText(id="a", text="permit(")], "does not parse"),
        ([PolicyText(id="a", text="permit(principal, action, resource);" * 2)], "exactly one"),
        ([PolicyText(id="a", text="permit(principal, action, resource);")] * 2, "duplicate"),
    ],
)
def test_load_rejects_bad_policies(engine: CedarEngine, policies: list[PolicyText], match: str) -> None:
    with pytest.raises(PolicyCompileError, match=match):
        engine.load(policies, HERMES_SCHEMA, [])


def test_load_rejects_bad_schema_and_entities(
    engine: CedarEngine, sample_entities: list[CedarEntity]
) -> None:
    with pytest.raises(PolicyCompileError):
        engine.load([], "namespace {", [])
    bad = CedarEntity.model_validate(
        {"uid": {"type": "Hermes::Role", "id": "r"}, "attrs": {"description": 5}, "parents": []}
    )
    with pytest.raises(PolicyCompileError):
        engine.load([], HERMES_SCHEMA, [*sample_entities, bad])


def test_decide_rejects_foreign_handle(engine: CedarEngine) -> None:
    with pytest.raises(PolicyCompileError):
        engine.decide(CompiledPolicies(generation=1, policy_ids=(), handle=object()), [])


def test_validate_reports_per_policy(engine: CedarEngine, sample_policies: list[PolicyText]) -> None:
    assert engine.validate(sample_policies, HERMES_SCHEMA) == ()
    bad = PolicyText(id="bad", text="permit(principal, action, resource) when { resource.nope == 1 };")
    problems = engine.validate([*sample_policies, bad], HERMES_SCHEMA)
    assert problems
    assert all(p.startswith("bad: ") for p in problems)
    assert engine.validate([], "namespace {")[0].startswith("schema: ")


def test_single_and_batched_decide_alike_with_extras_reading_stored_entities(
    engine: CedarEngine, sample_entities: list[CedarEntity]
) -> None:
    """A forbid reading a stored Hermes entity through an extra must apply to a lone request too."""
    fragment = (
        "namespace ExampleApp { entity Chat { profile: Hermes::Profile }; "
        'action "chat.open" in [Hermes::Action::"profile.view"] '
        "appliesTo { principal: [Hermes::User], resource: [Chat], context: Hermes::Context }; }"
    )
    policies = [
        PolicyText(id="open", text="permit(principal, action, resource is ExampleApp::Chat);"),
        PolicyText(
            id="no-host",
            text="forbid(principal, action, resource is ExampleApp::Chat) "
            'when { resource.profile.risk == "host" };',
        ),
    ]
    compiled = engine.load(policies, merged_schema((fragment,)), sample_entities)
    chat = EntityRef("ExampleApp::Chat", "c1")
    extra = (Entity(ref=chat, attrs={"profile": {"__entity": {"type": ASSISTANT.type, "id": ASSISTANT.id}}}),)
    req = _req("bob@example.com", ActionRef("ExampleApp", "chat.open"), chat, extra=extra)
    single = engine.decide(compiled, [req])
    pair = engine.decide(compiled, [req, req])
    assert [d.allow for d in single] == [False]
    assert [d.allow for d in pair] == [False, False]
    assert single[0].reasons == pair[0].reasons
