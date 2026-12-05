"""The compiled form of one snapshot generation, as produced by a ``PolicyEngine``."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class CompiledPolicies:
    """Policies, schema and entities of one generation, compiled once and reused for every decision.

    ``policy_ids`` are the stored ids in evaluation order; ``handle`` is engine-private state that only the
    engine that built it may read (other code treats it as opaque).
    """

    generation: int
    policy_ids: tuple[str, ...]
    handle: object
