"""Ports of the client: the Protocols its services need; adapters implement them, ``app.py`` wires them."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Protocol

from hermes_access_client.domain.decision import Decision, GroupLookup, Health, Request
from hermes_access_client.domain.engine import CompiledPolicies
from hermes_access_client.domain.errors import HermesAccessError
from hermes_access_client.domain.settings import AccessSettings
from hermes_access_client.domain.snapshot import CedarEntity, LoadedSnapshot, PolicyText


class SnapshotSource(Protocol):
    """Where a client reads the published snapshot from (file today; Redis reserved)."""

    def current(self) -> LoadedSnapshot | None:
        """The newest valid snapshot, reloading if it changed; the last good one if a reload failed; None
        before any valid snapshot was seen. Never raises for a bad new snapshot (fail closed, keep last
        good)."""
        ...

    def health(self) -> Health:
        """Generation, age, last reload error and source kind."""
        ...


class PolicyEngine(Protocol):
    """Evaluates Cedar. Client and admin both decide through the same engine (``CedarEngine``)."""

    def load(
        self,
        policies: Sequence[PolicyText],
        schema: str,
        entities: Sequence[CedarEntity],
        *,
        generation: int = 0,
    ) -> CompiledPolicies:
        """Compile one generation (schema, policy set, entities validated against the schema) once.

        Raises ``PolicyCompileError`` when any part does not parse or validate.
        """
        ...

    def decide(self, compiled: CompiledPolicies, requests: Sequence[Request]) -> list[Decision]:
        """Decide ``requests`` in order (batched). Deny by default, forbid beats permit; ``reasons`` hold the
        deciding stored policy ids. A request the engine cannot evaluate is denied with ``errors`` set."""
        ...

    def validate(self, policies: Sequence[PolicyText], schema: str) -> tuple[str, ...]:
        """Type-check policies against a schema; returns one message per problem (empty = valid)."""
        ...


class GroupSource(Protocol):
    """Resolves a user's verified groups from an identity token (e.g. the Cloudflare Access JWT)."""

    def groups_for(self, token: str, exp: float) -> GroupLookup:
        """Groups for ``token`` (cacheable until ``exp``, epoch seconds); unknown (not an error) on
        failure."""
        ...


class ConfigSource(Protocol):
    """Loads the access-control settings file."""

    def load(self, path: Path) -> AccessSettings:
        """Parse ``path`` as Settings v1 with every path resolved; raises ``ConfigError``."""
        ...


class Clock(Protocol):
    """Time, injectable for tests."""

    def now(self) -> float:
        """Seconds since the epoch."""
        ...


class IdentityFetchError(HermesAccessError):
    """The identity endpoint could not be fetched (network error, non-200, redirect or oversized body)."""


class IdentityFetch(Protocol):
    """One bounded HTTPS GET, injected into identity adapters so tests have no network."""

    def get(self, url: str, *, headers: Mapping[str, str], timeout_s: float, max_bytes: int) -> bytes:
        """The response body (at most ``max_bytes``); raises ``IdentityFetchError`` on any failure,
        non-200 answer, redirect or oversized body."""
        ...
