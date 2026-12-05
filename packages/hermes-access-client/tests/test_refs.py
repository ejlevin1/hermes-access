from __future__ import annotations

import pytest
from hermes_access_client.domain.decision import GroupLookup
from hermes_access_client.domain.errors import HermesAccessError
from hermes_access_client.domain.ids import user_id
from hermes_access_client.domain.refs import ActionRef, EntityRef


def test_entity_ref_round_trip_with_escapes() -> None:
    ref = EntityRef("Hermes::Profile", 'odd"name')
    assert EntityRef.parse(ref.cedar()) == ref
    assert EntityRef.parse('Hermes::Profile::"household"') == EntityRef("Hermes::Profile", "household")
    assert ref.namespace == "Hermes"


@pytest.mark.parametrize("bad", ["household", "Hermes::Profile::household", '::"x"', 'A::"x'])
def test_entity_ref_parse_rejects(bad: str) -> None:
    with pytest.raises(HermesAccessError):
        EntityRef.parse(bad)


def test_action_ref_parse_and_uid() -> None:
    action = ActionRef.parse('Hermes::Action::"profile.view"')
    assert action == ActionRef("Hermes", "profile.view")
    assert action.uid == EntityRef("Hermes::Action", "profile.view")
    assert str(ActionRef("ExampleApp", "feature.use")) == 'ExampleApp::Action::"feature.use"'


@pytest.mark.parametrize("bad", ['Hermes::Profile::"x"', 'Action::"x"'])
def test_action_ref_parse_rejects_non_actions(bad: str) -> None:
    with pytest.raises(HermesAccessError):
        ActionRef.parse(bad)


def test_refs_are_frozen_and_slotted() -> None:
    ref = EntityRef("Hermes::Board", "main")
    with pytest.raises(AttributeError):
        ref.id = "ops"  # pyright: ignore[reportAttributeAccessIssue]
    assert not hasattr(ref, "__dict__")


def test_user_id_lower_cases() -> None:
    assert user_id(" Alice@Example.COM ") == "alice@example.com"


def test_group_lookup() -> None:
    assert GroupLookup.known(frozenset({"g"})).groups_or_unknown == frozenset({"g"})
    assert GroupLookup.unknown("timeout").groups_or_unknown is None
