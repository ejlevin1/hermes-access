"""``CfAccessVerifier``: verifies Cloudflare Access JWTs (RS256 over the team's JWKS, cached for
``jwks_ttl_seconds``; unknown ``kid`` refetches once). Lane plugin implements."""

from __future__ import annotations

from hermes_access_client.domain.api_settings import CfAccessSettings

from ..ports import Clock, KeyFetcher, VerifiedIdentity  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only


class CfAccessVerifier:
    """``TokenVerifier`` over the team domain's ``/cdn-cgi/access/certs``."""

    def __init__(self, settings: CfAccessSettings, *, keys: KeyFetcher, clock: Clock) -> None:
        self._settings = settings
        self._keys = keys
        self._clock = clock

    def verify(self, jwt: str, *, admin: bool) -> VerifiedIdentity:
        """See ``TokenVerifier.verify``."""
        raise NotImplementedError("Cloudflare Access verification is not implemented yet")
