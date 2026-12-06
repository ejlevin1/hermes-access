"""Ports of the ``/access/v1`` API: identity verification, secrets, key fetching and time (fakes in
``testing.py``; real adapters in ``adapters/``)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol, TypeAlias

AudKind: TypeAlias = Literal["portal", "admin"]


@dataclass(frozen=True, slots=True, kw_only=True)
class VerifiedIdentity:
    """A verified Cloudflare Access identity: lower-case email, which AUD matched, expiry (epoch seconds)."""

    email: str
    aud_kind: AudKind
    exp: float


class TokenVerifier(Protocol):
    """Verifies a Cloudflare Access JWT (signature, ``iss``, ``aud``, ``exp``)."""

    def verify(self, jwt: str, *, admin: bool) -> VerifiedIdentity:
        """The identity in ``jwt``; ``admin`` True requires the admin AUD. Raises ``ApiError`` (401
        ``jwt_invalid``, 403 ``admin_required``, 503 ``auth_unavailable``)."""
        ...


class SecretReader(Protocol):
    """Reads a named secret (the portal token) from the Hermes secret source."""

    def get(self, name: str) -> str | None:
        """The secret's value, None when it is not set."""
        ...


class KeyFetcher(Protocol):
    """Fetches the signing keys (JWKS) document over HTTPS."""

    def fetch(self, url: str) -> bytes:
        """The response body of ``url`` (no redirects, timeout, body cap); raises ``OSError`` on failure."""
        ...


class Clock(Protocol):
    """Wall-clock time (rate-limit windows, JWKS cache, ``exp`` checks)."""

    def now(self) -> float:
        """Seconds since the epoch."""
        ...
