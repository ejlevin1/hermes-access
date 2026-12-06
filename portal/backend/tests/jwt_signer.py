"""A local RSA key that mints Cloudflare-Access-style RS256 JWTs and publishes the matching JWKS.

Reused by the bff and e2e lanes: tests choose email, AUD and expiry; nothing touches the network.
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Final

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

TEAM_DOMAIN: Final = "https://team.example.com"
PORTAL_AUD: Final = "a" * 64
ADMIN_AUD: Final = "b" * 64
KEY_ID: Final = "test-key-1"

Jwks = dict[str, list[dict[str, str]]]


def b64url(data: bytes) -> str:
    """Unpadded base64url (JWT encoding)."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(text: str) -> bytes:
    """Inverse of ``b64url``."""
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _uint(value: int) -> str:
    return b64url(value.to_bytes((value.bit_length() + 7) // 8, "big"))


def _new_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@dataclass(frozen=True, slots=True)
class TokenSpec:
    """Claims of one minted token (``aud`` is the raw AUD tag, e.g. ``PORTAL_AUD``)."""

    email: str
    aud: str
    exp: datetime
    issuer: str = TEAM_DOMAIN


@dataclass(frozen=True, slots=True)
class JwtSigner:
    """Mints tokens with ``key``; ``jwks()`` is what ``<team>/cdn-cgi/access/certs`` would serve."""

    kid: str = KEY_ID
    key: rsa.RSAPrivateKey = field(default_factory=_new_key, repr=False)

    def jwks(self) -> Jwks:
        """The public key as a JWKS document."""
        numbers = self.key.public_key().public_numbers()
        jwk = {"kty": "RSA", "kid": self.kid, "use": "sig", "alg": "RS256"}
        jwk |= {"n": _uint(numbers.n), "e": _uint(numbers.e)}
        return {"keys": [jwk]}

    def jwks_bytes(self) -> bytes:
        """``jwks()`` as a JSON body."""
        return json.dumps(self.jwks()).encode()

    def token(self, spec: TokenSpec) -> str:
        """A signed CF-style JWT for ``spec`` (issued 60 s before ``exp`` at the latest)."""
        issued = int(spec.exp.timestamp()) - 60
        claims: dict[str, object] = {
            "aud": [spec.aud],
            "email": spec.email,
            "exp": int(spec.exp.timestamp()),
            "iat": issued,
            "nbf": issued,
            "iss": spec.issuer,
            "type": "app",
            "identity_nonce": "nonce",
            "sub": "00000000-0000-0000-0000-000000000000",
            "country": "US",
        }
        return self.sign(claims)

    def sign(self, claims: dict[str, object], *, kid: str | None = None) -> str:
        """Sign arbitrary ``claims`` (for malformed-token tests)."""
        header = {"alg": "RS256", "kid": kid or self.kid, "typ": "JWT"}
        signing_input = f"{b64url(json.dumps(header).encode())}.{b64url(json.dumps(claims).encode())}"
        signature = self.key.sign(signing_input.encode("ascii"), padding.PKCS1v15(), hashes.SHA256())
        return f"{signing_input}.{b64url(signature)}"


def verify_with_jwks(token: str, jwks: Jwks) -> dict[str, object] | None:
    """Reference check of a token against a JWKS: the claims when the signature verifies, else ``None``."""
    head_b64, claims_b64, sig_b64 = token.split(".")
    header = json.loads(b64url_decode(head_b64))
    keys = [k for k in jwks["keys"] if k["kid"] == header.get("kid")]
    if not keys:
        return None
    n = int.from_bytes(b64url_decode(keys[0]["n"]), "big")
    e = int.from_bytes(b64url_decode(keys[0]["e"]), "big")
    public = rsa.RSAPublicNumbers(e, n).public_key()
    signed = f"{head_b64}.{claims_b64}".encode("ascii")
    try:
        public.verify(b64url_decode(sig_b64), signed, padding.PKCS1v15(), hashes.SHA256())
    except InvalidSignature:
        return None
    claims: dict[str, object] = json.loads(b64url_decode(claims_b64))
    return claims
