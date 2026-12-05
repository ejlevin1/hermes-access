"""``check``: one ad-hoc decision against a store state, through the same engine apps use."""

from __future__ import annotations

import re

from hermes_access_client.domain.decision import CONTEXT_APP, CONTEXT_CLIENT, REASON_GROUPS_UNKNOWN, Request
from hermes_access_client.ports import PolicyEngine

from hermes_access_admin.domain.reports import CheckRequest, CheckResult, StoreState
from hermes_access_admin.services.publisher import (
    enabled_policies,
    merged_state_schema,
    snapshot_entities,
)

CHECK_CLIENT = "admin-check"
CHECK_APP = "admin"
_FORBID_WITH_GROUP = re.compile(r"^\s*forbid\b.*\bHermes::Group\b", re.DOTALL)


def forbids_mention_groups(state: StoreState) -> bool:
    """True when an enabled forbid mentions ``Hermes::Group`` (unknown groups then cannot be decided)."""
    return any(_FORBID_WITH_GROUP.match(p.text) for p in state.policies if p.enabled)


def check_state(state: StoreState, req: CheckRequest, engine: PolicyEngine) -> CheckResult:
    """Decide ``req`` against ``state``; ``groups=None`` (unknown) fails closed like the client does."""
    if req.groups is None and forbids_mention_groups(state):
        return CheckResult(allow=False, policy_ids=(REASON_GROUPS_UNKNOWN,), generation=state.generation)
    compiled = engine.load(
        enabled_policies(state),
        merged_state_schema(state),
        snapshot_entities(state),
        generation=state.generation,
    )
    request = Request(
        principal=req.email,
        groups=req.groups,
        action=req.action,
        resource=req.resource,
        context={CONTEXT_CLIENT: CHECK_CLIENT, CONTEXT_APP: CHECK_APP, **req.context},
    )
    decision = engine.decide(compiled, [request])[0]
    return CheckResult(
        allow=decision.allow, policy_ids=decision.reasons, generation=state.generation, errors=decision.errors
    )
