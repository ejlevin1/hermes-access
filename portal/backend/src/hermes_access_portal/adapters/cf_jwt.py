"""``JwtVerifierPort`` for Cloudflare Access: RS256 against the team JWKS (``/cdn-cgi/access/certs``)."""

from __future__ import annotations

import base64
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from pydantic import BaseModel, ConfigDict, ValidationError

from hermes_access_portal.domain.records import AudKind, VerifiedIdentity
from hermes_access_portal.ports import ClockPort

logger = logging.getLogger(__name__)

JWKS_TTL_SECONDS: Final = 3600.0
REFETCH_FLOOR_SECONDS: Final = 60.0
JWKS_TIMEOUT_SECONDS: Final = 5.0
JWKS_PATH: Final = "/cdn-cgi/access/certs"


@dataclass(frozen=True, slots=True)
class CloudflareAccessConfig:
    """Team domain (``https://<team>.cloudflareaccess.com``) and the two application AUDs."""

    team_domain: str
    portal_aud: str
    admin_aud: str


class _Header(BaseModel):
    model_config = ConfigDict(extra="ignore")
    alg: str = ""
    kid: str = ""


class _Claims(BaseModel):
    model_config = ConfigDict(extra="ignore")
    iss: str = ""
    aud: str | list[str] = []
    email: str = ""
    exp: float = 0.0


class _Jwk(BaseModel):
    model_config = ConfigDict(extra="ignore")
    kid: str = ""
    kty: str = ""
    n: str = ""
    e: str = ""


class _Jwks(BaseModel):
    model_config = ConfigDict(extra="ignore")
    keys: list[_Jwk] = []


def _b64decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _public_key(jwk: _Jwk) -> rsa.RSAPublicKey:
    numbers = rsa.RSAPublicNumbers(
        int.from_bytes(_b64decode(jwk.e), "big"), int.from_bytes(_b64decode(jwk.n), "big")
    )
    return numbers.public_key()


@dataclass(slots=True)
class _KeyCache:
    keys: dict[str, rsa.RSAPublicKey]
    fetched_at: datetime | None = None


class CloudflareJwtVerifier:
    """Checks signature, issuer, AUD (portal or admin) and expiry; JWKS cached, refreshed on unknown kid."""

    def __init__(
        self, *, config: CloudflareAccessConfig, client: httpx.AsyncClient, clock: ClockPort
    ) -> None:
        self._config = config
        self._client = client
        self._clock = clock
        self._cache = _KeyCache(keys={})

    @property
    def _issuer(self) -> str:
        team = self._config.team_domain.strip().rstrip("/")
        return team if team.startswith(("https://", "http://")) else f"https://{team}"

    async def verify(self, jwt: str) -> VerifiedIdentity | None:
        """The identity in ``jwt``, or ``None`` when it does not verify."""
        if not (self._config.team_domain and self._config.portal_aud and self._config.admin_aud):
            return None
        parts = jwt.split(".")
        if len(parts) != 3:  # noqa: PLR2004 - header.claims.signature
            return None
        try:
            header = _Header.model_validate_json(_b64decode(parts[0]))
            claims = _Claims.model_validate_json(_b64decode(parts[1]))
            signature = _b64decode(parts[2])
        except (ValueError, ValidationError):
            return None
        if header.alg != "RS256" or not await self._signature_ok(header.kid, parts, signature):
            return None
        return self._identity(claims)

    async def _signature_ok(self, kid: str, parts: list[str], signature: bytes) -> bool:
        key = await self._key(kid)
        if key is None:
            return False
        signed = f"{parts[0]}.{parts[1]}".encode("ascii", errors="replace")
        try:
            key.verify(signature, signed, padding.PKCS1v15(), hashes.SHA256())
        except InvalidSignature:
            return False
        return True

    def _identity(self, claims: _Claims) -> VerifiedIdentity | None:
        now = self._clock.now().timestamp()
        auds = [claims.aud] if isinstance(claims.aud, str) else claims.aud
        kind = self._aud_kind(auds)
        if kind is None or claims.iss.rstrip("/") != self._issuer or not claims.email:
            return None
        if claims.exp <= now:
            return None
        return VerifiedIdentity(email=claims.email, aud=kind, exp=datetime.fromtimestamp(claims.exp, UTC))

    def _aud_kind(self, auds: list[str]) -> AudKind | None:
        if self._config.admin_aud in auds:
            return "admin"
        if self._config.portal_aud in auds:
            return "portal"
        return None

    async def _key(self, kid: str) -> rsa.RSAPublicKey | None:
        now = self._clock.now()
        fetched = self._cache.fetched_at
        age = (now - fetched).total_seconds() if fetched else None
        if (
            age is None
            or age >= JWKS_TTL_SECONDS
            or (kid not in self._cache.keys and age >= REFETCH_FLOOR_SECONDS)
        ):
            await self._refresh(now)
        return self._cache.keys.get(kid)

    async def _refresh(self, now: datetime) -> None:
        self._cache.fetched_at = now  # failed fetches are throttled by the same floor
        try:
            response = await self._client.get(
                f"{self._issuer}{JWKS_PATH}", timeout=JWKS_TIMEOUT_SECONDS, follow_redirects=False
            )
            response.raise_for_status()
            jwks = _Jwks.model_validate_json(response.content)
            keys = {k.kid: _public_key(k) for k in jwks.keys if k.kty == "RSA" and k.kid}
        except (httpx.HTTPError, ValidationError, ValueError) as exc:
            logger.warning("cloudflare JWKS fetch failed: %s", type(exc).__name__)
            return
        self._cache.keys = keys
