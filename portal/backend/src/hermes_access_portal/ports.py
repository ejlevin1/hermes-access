"""Ports of the portal: async Protocols the services depend on; adapters and test fakes implement them."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from hermes_access_portal.domain.records import (
    CachedLinks,
    GatewayReply,
    GraphUser,
    HttpMethod,
    QueryParams,
    VerifiedIdentity,
)


class GatewayPort(Protocol):
    """The plugin's ``/access/v1`` API on the Hermes gateway."""

    async def forward(
        self, method: HttpMethod, path: str, query: QueryParams, body: bytes | None, jwt: str
    ) -> GatewayReply:
        """Send one request (``X-Hermes-User-JWT`` + portal bearer token) and return the reply verbatim.

        Raises ``GatewayUnreachableError`` on a connect error or timeout.
        """
        ...

    async def health(self) -> GatewayReply:
        """``GET health`` (no JWT); raises ``GatewayUnreachableError`` when the gateway does not answer."""
        ...


class GraphPort(Protocol):
    """Microsoft Graph (app-only token) for a user's Entra groups."""

    async def groups_for(self, email: str) -> GraphUser | None:
        """The user and their groups; ``None`` when Graph has no such user.

        Raises ``GraphUnavailableError`` when Graph or the token endpoint fails.
        """
        ...


class LinksCachePort(Protocol):
    """Last-good ``GET me/apps`` replies, keyed by the caller's email."""

    async def get(self, email: str) -> CachedLinks | None:
        """The cached links of ``email``, or ``None``."""
        ...

    async def put(self, email: str, links: CachedLinks) -> None:
        """Replace the cached links of ``email``."""
        ...


class JwtVerifierPort(Protocol):
    """Local verification of a Cloudflare Access JWT (signature via the team JWKS, AUD, expiry)."""

    async def verify(self, jwt: str) -> VerifiedIdentity | None:
        """The identity in ``jwt``, or ``None`` when it is invalid, expired or for an unknown AUD."""
        ...


class ClockPort(Protocol):
    """Time, injectable so services and tests never touch the wall clock."""

    def now(self) -> datetime:
        """The current time, timezone-aware (UTC)."""
        ...

    async def sleep(self, seconds: float) -> None:
        """Wait ``seconds``."""
        ...
