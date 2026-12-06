"""In-memory fakes of every portal port (shared by the bff and e2e lanes); no I/O, no wall clock."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from hermes_access_portal.domain.errors import GatewayUnreachableError, GraphUnavailableError
from hermes_access_portal.domain.records import (
    CachedLinks,
    GatewayReply,
    GraphUser,
    HttpMethod,
    QueryParams,
    VerifiedIdentity,
)

T0 = datetime(2026, 1, 1, tzinfo=UTC)
"""The fake clock's start (fixed, timezone-aware)."""

OK_EMPTY = GatewayReply(status=200, body=b"{}")


@dataclass(frozen=True, slots=True)
class GatewayCall:
    """One recorded ``FakeGateway.forward`` call."""

    method: HttpMethod
    path: str
    query: QueryParams
    body: bytes | None
    jwt: str


@dataclass(slots=True)
class FakeGateway:
    """Records calls; answers from a per-route script, then ``default``; ``unreachable`` raises."""

    default: GatewayReply = OK_EMPTY
    health_reply: GatewayReply = field(
        default_factory=lambda: GatewayReply(
            status=200, body=b'{"status":"ok","api":"v1","version":"0.0.0","configured":true}'
        )
    )
    unreachable: bool = False
    calls: list[GatewayCall] = field(default_factory=lambda: [])
    health_calls: int = 0
    _script: dict[tuple[str, str], deque[GatewayReply | Exception]] = field(default_factory=lambda: {})

    def script(self, method: HttpMethod, path: str, *replies: GatewayReply | Exception) -> None:
        """Queue ``replies`` (or exceptions to raise) for ``method path``, consumed in order."""
        self._script.setdefault((method, path), deque()).extend(replies)

    async def forward(
        self, method: HttpMethod, path: str, query: QueryParams, body: bytes | None, jwt: str
    ) -> GatewayReply:
        self.calls.append(GatewayCall(method=method, path=path, query=query, body=body, jwt=jwt))
        if self.unreachable:
            raise GatewayUnreachableError("fake gateway unreachable")
        queued = self._script.get((method, path))
        reply = queued.popleft() if queued else self.default
        if isinstance(reply, Exception):
            raise reply
        return reply

    async def health(self) -> GatewayReply:
        self.health_calls += 1
        if self.unreachable:
            raise GatewayUnreachableError("fake gateway unreachable")
        return self.health_reply


@dataclass(slots=True)
class FakeGraph:
    """Graph users by (normalised) email; ``unavailable`` raises ``GraphUnavailableError``."""

    users: dict[str, GraphUser] = field(default_factory=lambda: {})
    unavailable: bool = False
    calls: list[str] = field(default_factory=lambda: [])

    def add(self, user: GraphUser) -> None:
        self.users[user.email.strip().lower()] = user

    async def groups_for(self, email: str) -> GraphUser | None:
        self.calls.append(email)
        if self.unavailable:
            raise GraphUnavailableError("fake graph unavailable")
        return self.users.get(email.strip().lower())


@dataclass(slots=True)
class MemoryLinksCache:
    """``LinksCachePort`` in a dict."""

    entries: dict[str, CachedLinks] = field(default_factory=lambda: {})

    async def get(self, email: str) -> CachedLinks | None:
        return self.entries.get(email)

    async def put(self, email: str, links: CachedLinks) -> None:
        self.entries[email] = links


@dataclass(slots=True)
class FakeVerifier:
    """Maps known JWT strings to identities; anything else does not verify."""

    identities: dict[str, VerifiedIdentity] = field(default_factory=lambda: {})
    calls: list[str] = field(default_factory=lambda: [])

    def allow(self, jwt: str, identity: VerifiedIdentity) -> None:
        self.identities[jwt] = identity

    async def verify(self, jwt: str) -> VerifiedIdentity | None:
        self.calls.append(jwt)
        return self.identities.get(jwt)


@dataclass(slots=True)
class FakeClock:
    """Manual time: ``sleep`` records the wait and advances ``now`` (never blocks)."""

    current: datetime = T0
    sleeps: list[float] = field(default_factory=lambda: [])

    def now(self) -> datetime:
        return self.current

    def advance(self, seconds: float) -> None:
        self.current += timedelta(seconds=seconds)

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.advance(seconds)
