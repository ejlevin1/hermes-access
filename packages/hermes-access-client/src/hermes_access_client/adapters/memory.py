"""In-memory adapters for tests and embedding: fakes of every client port.

``MemorySnapshotSource``, ``FakePolicyEngine``, ``StaticGroupSource`` and ``FakeClock``. A real source adapter
must pass the same contract tests as ``MemorySnapshotSource``.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence

from hermes_access_client.domain.decision import Decision, GroupLookup, Health, Request
from hermes_access_client.domain.engine import CompiledPolicies
from hermes_access_client.domain.snapshot import CedarEntity, LoadedSnapshot, PolicyText, Snapshot
from hermes_access_client.ports import Clock


class FakeClock:
    """``Clock`` that only moves when told."""

    def __init__(self, start: float = 0.0) -> None:
        self._now = start

    def now(self) -> float:
        """The current fake time."""
        return self._now

    def advance(self, seconds: float) -> None:
        """Move time forward."""
        self._now += seconds


class MemorySnapshotSource:
    """``SnapshotSource`` holding a snapshot set by the test (``publish``)."""

    def __init__(self, clock: Clock | None = None) -> None:
        self._clock: Clock = clock if clock is not None else FakeClock()
        self._loaded: LoadedSnapshot | None = None
        self.last_error: str | None = None

    def publish(self, snapshot: Snapshot) -> None:
        """Make ``snapshot`` current."""
        self._loaded = LoadedSnapshot(snapshot=snapshot, loaded_at=self._clock.now(), source_kind="memory")

    def current(self) -> LoadedSnapshot | None:
        """The last published snapshot."""
        return self._loaded

    def health(self) -> Health:
        """Generation, age since publish, ``memory``."""
        loaded = self._loaded
        if loaded is None:
            return Health(generation=None, age_s=None, last_error=self.last_error, source_kind="memory")
        age = max(0.0, self._clock.now() - loaded.snapshot.published_at.timestamp())
        return Health(
            generation=loaded.snapshot.generation,
            age_s=age,
            last_error=self.last_error,
            source_kind="memory",
        )


class FakePolicyEngine:
    """``PolicyEngine`` allowing exactly the (principal, action name, resource id) triples it was given.

    Counts ``load`` and ``decide`` calls so tests can prove per-generation compilation and cache hits.
    """

    def __init__(self, allow: Collection[tuple[str, str, str]] = ()) -> None:
        self.allow = set(allow)
        self.load_calls = 0
        self.decide_calls = 0

    def load(
        self,
        policies: Sequence[PolicyText],
        schema: str,
        entities: Sequence[CedarEntity],
        *,
        generation: int = 0,
    ) -> CompiledPolicies:
        """Record the call; the handle is the generation."""
        del schema, entities
        self.load_calls += 1
        return CompiledPolicies(
            generation=generation, policy_ids=tuple(p.id for p in policies), handle=generation
        )

    def decide(self, compiled: CompiledPolicies, requests: Sequence[Request]) -> list[Decision]:
        """Allow the configured triples, deny the rest."""
        self.decide_calls += 1
        return [
            Decision(
                allow=(r.principal, r.action.name, r.resource.id) in self.allow,
                generation=compiled.generation,
            )
            for r in requests
        ]

    def validate(self, policies: Sequence[PolicyText], schema: str) -> tuple[str, ...]:
        """Every policy is valid."""
        del policies, schema
        return ()


class StaticGroupSource:
    """``GroupSource`` answering from a fixed token -> groups map."""

    def __init__(self, groups_by_token: dict[str, frozenset[str]]) -> None:
        self._groups_by_token = groups_by_token

    def groups_for(self, token: str, exp: float) -> GroupLookup:
        """Known groups for a mapped token, unknown otherwise."""
        del exp
        groups = self._groups_by_token.get(token)
        if groups is None:
            return GroupLookup.unknown("unknown token")
        return GroupLookup.known(groups)
