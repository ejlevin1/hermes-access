"""Impact of a change: decisions that flip between two states.

Every user x Hermes action x inventory resource is decided in both states through the injected engine, with
the user's stored groups and the context ``client=impact``. The report lists gains and losses per user in a
fixed order (principal, action, resource).
"""

from __future__ import annotations

from collections.abc import Iterator

from hermes_access_client.domain.decision import CONTEXT_APP, CONTEXT_CLIENT, Request
from hermes_access_client.domain.hermes_schema import HERMES_ACTIONS
from hermes_access_client.domain.refs import (
    BOARD_TYPE,
    GROUP_TYPE,
    HERMES_NAMESPACE,
    PROFILE_TYPE,
    USER_TYPE,
    ActionRef,
    EntityRef,
)
from hermes_access_client.ports import PolicyEngine

from hermes_access_admin.domain.reports import ImpactEntry, ImpactReport, StoreState
from hermes_access_admin.services.publisher import enabled_policies, merged_state_schema, snapshot_entities

IMPACT_CONTEXT = {CONTEXT_CLIENT: "impact", CONTEXT_APP: "admin"}
_Key = tuple[str, str, EntityRef]
"""(principal email, action name, resource)."""


def _resource_type(action_name: str) -> str:
    return BOARD_TYPE if action_name.startswith("board.") else PROFILE_TYPE


def _users(state: StoreState) -> dict[str, frozenset[str]]:
    """Each live user's email -> stored group ids."""
    return {
        e.ref.id: frozenset(p.id for p in e.parents if p.type == GROUP_TYPE)
        for e in state.entities
        if e.ref.type == USER_TYPE
    }


def _requests(state: StoreState, principals: dict[str, frozenset[str]]) -> Iterator[tuple[_Key, Request]]:
    resources = [e.ref for e in state.entities if not e.gone and e.ref.type in (PROFILE_TYPE, BOARD_TYPE)]
    for email, groups in sorted(principals.items()):
        for action in HERMES_ACTIONS:
            for resource in resources:
                if resource.type != _resource_type(action):
                    continue
                request = Request(
                    principal=email,
                    groups=groups,
                    action=ActionRef(HERMES_NAMESPACE, action),
                    resource=resource,
                    context=IMPACT_CONTEXT,
                )
                yield (email, action, resource), request


def decisions(state: StoreState, engine: PolicyEngine) -> dict[_Key, bool]:
    """Allow/deny of every user x Hermes action x resource of ``state``."""
    compiled = engine.load(
        enabled_policies(state),
        merged_state_schema(state),
        snapshot_entities(state),
        generation=state.generation,
    )
    pairs = list(_requests(state, _users(state)))
    answers = engine.decide(compiled, [req for _, req in pairs])
    return {key: answer.allow for (key, _), answer in zip(pairs, answers, strict=True)}


def _entry(key: _Key, *, before: bool, after: bool) -> ImpactEntry:
    email, action, resource = key
    return ImpactEntry(
        principal=email,
        action=ActionRef(HERMES_NAMESPACE, action),
        resource=resource,
        before=before,
        after=after,
    )


def compute_impact(before: StoreState, after: StoreState, *, engine: PolicyEngine) -> ImpactReport:
    """Evaluate every user x Hermes action x matching resource in both states; report the flips."""
    old, new = decisions(before, engine), decisions(after, engine)
    keys = sorted(old.keys() | new.keys(), key=lambda k: (k[0], k[1], k[2].type, k[2].id))
    gained: list[ImpactEntry] = []
    lost: list[ImpactEntry] = []
    for key in keys:
        was, now = old.get(key, False), new.get(key, False)
        if now and not was:
            gained.append(_entry(key, before=was, after=now))
        elif was and not now:
            lost.append(_entry(key, before=was, after=now))
    return ImpactReport(gained=tuple(gained), lost=tuple(lost), evaluated=len(keys))
