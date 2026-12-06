"""``JwtVerifierPort`` for Cloudflare Access: RS256 against the team JWKS (``/cdn-cgi/access/certs``)."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx

from hermes_access_portal.domain.records import VerifiedIdentity
from hermes_access_portal.ports import ClockPort

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class CloudflareAccessConfig:
    """Team domain (``https://<team>.cloudflareaccess.com``) and the two application AUDs."""

    team_domain: str
    portal_aud: str
    admin_aud: str


class CloudflareJwtVerifier:
    """Checks signature, issuer, AUD (portal or admin) and expiry; JWKS cached, refreshed on unknown kid."""

    def __init__(
        self, *, config: CloudflareAccessConfig, client: httpx.AsyncClient, clock: ClockPort
    ) -> None:
        self._config = config
        self._client = client
        self._clock = clock

    async def verify(self, jwt: str) -> VerifiedIdentity | None:
        """The identity in ``jwt``, or ``None`` when it does not verify."""
        raise NotImplementedError
