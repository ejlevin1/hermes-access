"""Impact of a change: decisions that flip between two states (stub; admin lane)."""

from __future__ import annotations

from hermes_access_client.ports import PolicyEngine

from hermes_access_admin.domain.reports import ImpactReport, StoreState


def compute_impact(before: StoreState, after: StoreState, *, engine: PolicyEngine) -> ImpactReport:
    """Evaluate every user x Hermes action x matching resource in both states; report the flips."""
    raise NotImplementedError("admin lane")
