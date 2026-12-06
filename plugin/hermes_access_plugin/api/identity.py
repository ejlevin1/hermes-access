"""Request authentication: portal bearer token (constant-time digest compare) + Cloudflare Access JWT."""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import replace

from hermes_access_client.domain.api_settings import ApiSettings

from ..ports import SecretReader, TokenVerifier, VerifiedIdentity  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only
from .errors import ApiError

_BEARER = "bearer "


def _digest(value: str) -> bytes:
    return hashlib.sha256(value.encode("utf-8")).digest()


def check_portal_token(header: str | None, *, settings: ApiSettings, secrets: SecretReader) -> None:
    """Accept ``Authorization: Bearer <token>`` equal to the secret ``settings.token_env``; raises
    ``ApiError`` (401 ``token_invalid``, 503 ``not_configured`` when the secret is absent)."""
    expected = secrets.get(settings.token_env)
    if not expected:
        raise ApiError(503, "not_configured", "the portal token is not configured")
    presented = ""
    if header is not None and header[: len(_BEARER)].lower() == _BEARER:
        presented = header[len(_BEARER) :].strip()
    if not hmac.compare_digest(_digest(presented), _digest(expected)) or not presented:
        raise ApiError(401, "token_invalid", "invalid portal token")


def authenticate(jwt_header: str | None, *, admin: bool, verifier: TokenVerifier) -> VerifiedIdentity:
    """The verified identity of ``X-Hermes-User-JWT`` (email lower-case); raises ``ApiError``."""
    token = (jwt_header or "").strip()
    if not token:
        raise ApiError(401, "jwt_invalid", "missing user token")
    identity = verifier.verify(token, admin=admin)
    return replace(identity, email=identity.email.strip().lower())
