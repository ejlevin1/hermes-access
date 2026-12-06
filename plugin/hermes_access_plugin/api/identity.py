"""Request authentication: portal bearer token (constant-time digest compare) + Cloudflare Access JWT."""

from __future__ import annotations

from hermes_access_client.domain.api_settings import ApiSettings

from ..ports import SecretReader, TokenVerifier, VerifiedIdentity  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only


def check_portal_token(header: str | None, *, settings: ApiSettings, secrets: SecretReader) -> None:
    """Accept ``Authorization: Bearer <token>`` equal to the secret ``settings.token_env``; raises
    ``ApiError`` (401 ``token_invalid``, 503 ``not_configured`` when the secret is absent)."""
    raise NotImplementedError("portal token check is not implemented yet")


def authenticate(jwt_header: str | None, *, admin: bool, verifier: TokenVerifier) -> VerifiedIdentity:
    """The verified identity of ``X-Hermes-User-JWT`` (email lower-case); raises ``ApiError``."""
    raise NotImplementedError("JWT authentication is not implemented yet")
