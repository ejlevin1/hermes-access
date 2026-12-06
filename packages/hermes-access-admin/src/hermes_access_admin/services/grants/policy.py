"""``GrantPolicy`` -> one admin-owned Cedar policy (lane grants implements)."""

from __future__ import annotations

from hermes_access_admin.domain.changes import GrantPolicy
from hermes_access_admin.services.working import WorkingState


def grant_policy_text(op: GrantPolicy) -> str:
    """The Cedar statement of ``op`` (``permit``/``forbid`` over ``Hermes::Action::"<action>"``)."""
    raise NotImplementedError("grant policies are not implemented yet")


def grant_policy(work: WorkingState, op: GrantPolicy) -> None:
    """Add the policy of ``op`` (id generated when None); ``ConflictError`` on a duplicate id."""
    raise NotImplementedError("grant policies are not implemented yet")
