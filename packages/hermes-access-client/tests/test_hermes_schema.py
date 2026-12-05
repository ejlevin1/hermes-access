"""The bundled ``Hermes::`` schema parses in cedarpy and type-checks the policy shapes the docs promise."""

# pyright: reportUnknownMemberType=false

from __future__ import annotations

import cedarpy
import pytest
from hermes_access_client.domain.hermes_schema import (
    HERMES_ACTIONS,
    HERMES_SCHEMA,
    HERMES_SCHEMA_VERSION,
    merged_schema,
)

VALID_POLICIES = [
    'permit(principal, action == Hermes::Action::"profile.view", resource is Hermes::Profile) '
    'when { resource.tags.contains("home") };',
    'forbid(principal, action == Hermes::Action::"profile.chat.write", resource is Hermes::Profile) '
    'when { resource.risk == "host" };',
    'permit(principal in Hermes::Role::"family", action in [Hermes::Action::"board.view", '
    'Hermes::Action::"board.act"], resource is Hermes::Board) when { resource.tags.contains("main") };',
    'permit(principal in Hermes::Group::"local:family", action == Hermes::Action::"profile.view", resource);',
    'forbid(principal, action, resource) when { principal.attrs.contains("blocked=true") };',
    'permit(principal, action == Hermes::Action::"board.view", resource is Hermes::Board) '
    'when { resource has tenant && resource.tenant == "home" && context.app == "example-app" };',
]

INVALID_POLICIES = [
    'permit(principal, action == Hermes::Action::"profile.view", resource) when { resource.nope == 1 };',
    'permit(principal, action == Hermes::Action::"profile.delete", resource);',
    'permit(principal, action == Hermes::Action::"board.view", resource is Hermes::Profile);',
    # tags is a Set: `in` is hierarchy only, so this does not type-check.
    'permit(principal, action == Hermes::Action::"profile.view", resource) when { "home" in resource.tags };',
]


def test_schema_parses() -> None:
    assert HERMES_SCHEMA_VERSION == 1
    cedarpy.Schema.from_str(HERMES_SCHEMA)
    for action in HERMES_ACTIONS:
        assert f'"{action}"' in HERMES_SCHEMA


@pytest.mark.parametrize("policy", VALID_POLICIES)
def test_sample_policy_validates(policy: str) -> None:
    result = cedarpy.validate_policies(policy, HERMES_SCHEMA)
    assert result.validation_passed, [e.error for e in result.errors]


@pytest.mark.parametrize("policy", INVALID_POLICIES)
def test_invalid_policy_is_rejected(policy: str) -> None:
    result = cedarpy.validate_policies(policy, HERMES_SCHEMA)
    assert not result.validation_passed


def test_group_in_role_path_decides_allow() -> None:
    entities = (
        '[{"uid":{"type":"Hermes::User","id":"alice@example.com"},'
        '"attrs":{"email":"alice@example.com","attrs":[]},"parents":[{"type":"Hermes::Group","id":"g1"}]},'
        '{"uid":{"type":"Hermes::Group","id":"g1"},"attrs":{"kind":"entra","name":"family"},'
        '"parents":[{"type":"Hermes::Role","id":"family"}]},'
        '{"uid":{"type":"Hermes::Role","id":"family"},"attrs":{"description":""},"parents":[]},'
        '{"uid":{"type":"Hermes::Profile","id":"household"},'
        '"attrs":{"tier":"t","risk":"none","tags":["home"],"description":""},"parents":[]}]'
    )
    request = {
        "principal": 'Hermes::User::"alice@example.com"',
        "action": 'Hermes::Action::"profile.view"',
        "resource": 'Hermes::Profile::"household"',
        "context": {"client": "web", "app": "example-app"},
    }
    policy = 'permit(principal in Hermes::Role::"family", action, resource);'
    result = cedarpy.is_authorized(request, policy, entities, HERMES_SCHEMA)
    assert result.allowed


def test_merged_schema_accepts_app_fragment_with_cross_namespace_action_parent() -> None:
    fragment = (
        "namespace ExampleApp { entity Feature; "
        'action "feature.use" in [Hermes::Action::"profile.view"] '
        "appliesTo { principal: [Hermes::User], resource: [Feature], context: Hermes::Context }; }"
    )
    schema = merged_schema((fragment,))
    policy = 'permit(principal, action in Hermes::Action::"profile.view", resource is ExampleApp::Feature);'
    assert cedarpy.validate_policies(policy, schema).validation_passed
