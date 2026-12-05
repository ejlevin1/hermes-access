"""``DecisionCache``: memo of ``allowed`` results keyed by user, groups, action, type and generation (stub).

A new generation invalidates every entry; size is bounded (the client lane picks the eviction policy).
"""

from __future__ import annotations

from dataclasses import dataclass

from hermes_access_client.domain.refs import ActionRef

_LANE = "client lane"


@dataclass(frozen=True, slots=True, kw_only=True)
class CacheKey:
    """What an ``allowed`` answer depends on."""

    user: str
    groups: frozenset[str] | None
    action: ActionRef
    resource_type: str
    generation: int


class DecisionCache:
    """Bounded memo of ``allowed`` answers."""

    def __init__(self, *, max_entries: int = 4096) -> None:
        self._max_entries = max_entries

    def get(self, key: CacheKey) -> frozenset[str] | None:
        """The cached answer, or None."""
        raise NotImplementedError(_LANE)

    def put(self, key: CacheKey, value: frozenset[str]) -> None:
        """Store an answer (dropping entries of older generations)."""
        raise NotImplementedError(_LANE)
