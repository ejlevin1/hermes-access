"""``CfAccessVerifier``: verifies Cloudflare Access JWTs (RS256 over the team's JWKS, cached for
``jwks_ttl_seconds``; an unknown ``kid`` refetches at most once a minute)."""

from __future__ import annotations

import json
from typing import Any, Final

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from hermes_access_client.domain.api_settings import CfAccessSettings

from ..api.errors import ApiError  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only
from ..ports import AudKind, Clock, KeyFetcher, VerifiedIdentity  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only
from .jwks_cache import JwksCache, b64url_decode

MAX_TOKEN_BYTES: Final = 8192
EXP_LEEWAY_S: Final = 60.0
MAX_EMAIL: Final = 254
_SPACE: Final = 32
_DEL: Final = 127


def _invalid(why: str) -> ApiError:
    return ApiError(401, "jwt_invalid", f"invalid token: {why}")


def _json_object(segment: str, what: str) -> dict[str, Any]:
    try:
        value = json.loads(b64url_decode(segment))
    except ValueError as exc:
        raise _invalid(f"malformed {what}") from exc
    if not isinstance(value, dict):
        raise _invalid(f"malformed {what}")
    return value  # pyright: ignore[reportUnknownVariableType]


def _number(claims: dict[str, Any], name: str) -> float | None:
    value = claims.get(name)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _invalid(f"bad {name}")
    return float(value)


def _audiences(claims: dict[str, Any]) -> set[str]:
    aud = claims.get("aud")
    if isinstance(aud, str):
        return {aud}
    if isinstance(aud, list) and all(isinstance(a, str) for a in aud):  # pyright: ignore[reportUnknownVariableType]
        return set(aud)  # pyright: ignore[reportUnknownArgumentType]
    return set()


def _email(claims: dict[str, Any]) -> str:
    email = claims.get("email")
    if not isinstance(email, str) or not email.strip() or len(email) > MAX_EMAIL:
        raise _invalid("email claim missing")
    if any(ord(ch) < _SPACE or ord(ch) == _DEL for ch in email):
        raise _invalid("email claim malformed")
    return email.strip().lower()


class CfAccessVerifier:
    """``TokenVerifier`` over the team domain's ``/cdn-cgi/access/certs``."""

    def __init__(self, settings: CfAccessSettings, *, keys: KeyFetcher, clock: Clock) -> None:
        self._settings = settings
        self._clock = clock
        self._cache = JwksCache(
            f"{settings.team_domain}/cdn-cgi/access/certs",
            ttl_s=float(settings.jwks_ttl_seconds),
            keys=keys,
            clock=clock,
        )

    def verify(self, jwt: str, *, admin: bool) -> VerifiedIdentity:
        """See ``TokenVerifier.verify``."""
        claims = self._signed_claims(jwt)
        kind = self._aud_kind(claims)
        self._check_times(claims)
        if admin and kind != "admin":
            raise ApiError(403, "admin_required", "admin access required")
        exp = _number(claims, "exp")
        assert exp is not None
        return VerifiedIdentity(email=_email(claims), aud_kind=kind, exp=exp)

    def _signed_claims(self, jwt: str) -> dict[str, Any]:
        if len(jwt) > MAX_TOKEN_BYTES:
            raise _invalid("too large")
        parts = jwt.split(".")
        if len(parts) != 3 or not all(parts):  # noqa: PLR2004
            raise _invalid("not a JWT")
        header = _json_object(parts[0], "header")
        if header.get("alg") != "RS256":
            raise _invalid("unsupported algorithm")
        kid = header.get("kid")
        if not isinstance(kid, str) or not kid:
            raise _invalid("missing kid")
        key = self._cache.key_for(kid)
        if key is None:
            raise _invalid("unknown signing key")
        try:
            key.verify(
                b64url_decode(parts[2]),
                f"{parts[0]}.{parts[1]}".encode("ascii"),
                padding.PKCS1v15(),
                hashes.SHA256(),
            )
        except (InvalidSignature, ValueError, UnicodeEncodeError) as exc:
            raise _invalid("bad signature") from exc
        return _json_object(parts[1], "payload")

    def _aud_kind(self, claims: dict[str, Any]) -> AudKind:
        if claims.get("iss") != self._settings.team_domain:
            raise _invalid("wrong issuer")
        audiences = _audiences(claims)
        if self._settings.admin_aud in audiences:
            return "admin"
        if self._settings.portal_aud in audiences:
            return "portal"
        raise _invalid("wrong audience")

    def _check_times(self, claims: dict[str, Any]) -> None:
        now = self._clock.now()
        exp = _number(claims, "exp")
        if exp is None:
            raise _invalid("exp missing")
        if now > exp + EXP_LEEWAY_S:
            raise _invalid("expired")
        for name in ("nbf", "iat"):
            value = _number(claims, name)
            if value is not None and value > now:
                raise _invalid(f"{name} in the future")
