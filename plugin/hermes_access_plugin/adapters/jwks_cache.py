"""``JwksCache``: the team's RSA signing keys, cached for a TTL, refetched for an unknown ``kid`` at most once
per ``REFETCH_FLOOR_S`` (no fetch storm from forged tokens)."""

from __future__ import annotations

import base64
import binascii
import json
import logging
import threading
from typing import Any, Final, cast

from cryptography.hazmat.primitives.asymmetric import rsa

from ..api.errors import ApiError  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only
from ..ports import Clock, KeyFetcher  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only

log = logging.getLogger(__name__)

REFETCH_FLOOR_S: Final = 60.0
FAILURE_BACKOFF_S: Final = 5.0
MAX_KEYS: Final = 10


def b64url_decode(segment: str) -> bytes:
    """Decode a base64url segment (padding optional); ``ValueError`` when malformed."""
    try:
        return base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4))
    except (binascii.Error, ValueError) as exc:
        raise ValueError("bad base64url") from exc


def parse_jwks(body: bytes) -> dict[str, rsa.RSAPublicKey]:
    """RSA keys of a JWKS document by ``kid`` (at most ``MAX_KEYS``); ``ValueError`` when unusable."""
    try:
        document = json.loads(body)
    except ValueError as exc:
        raise ValueError("JWKS is not JSON") from exc
    doc = cast("dict[str, Any]", document) if isinstance(document, dict) else {}
    entries = doc.get("keys")
    if not isinstance(entries, list):
        raise ValueError("JWKS has no keys")
    keys: dict[str, rsa.RSAPublicKey] = {}
    for raw in cast("list[Any]", entries)[:MAX_KEYS]:
        if not isinstance(raw, dict):
            continue
        entry = cast("dict[str, Any]", raw)
        if entry.get("kty") != "RSA":
            continue
        kid, n, e = entry.get("kid"), entry.get("n"), entry.get("e")
        if not (isinstance(kid, str) and isinstance(n, str) and isinstance(e, str)):
            continue
        try:
            numbers = rsa.RSAPublicNumbers(
                int.from_bytes(b64url_decode(e), "big"), int.from_bytes(b64url_decode(n), "big")
            )
            keys[kid] = numbers.public_key()
        except ValueError:
            continue
    if not keys:
        raise ValueError("JWKS has no usable RSA key")
    return keys


class JwksCache:
    """Thread-safe key cache over a ``KeyFetcher`` and a ``Clock``."""

    def __init__(self, url: str, *, ttl_s: float, keys: KeyFetcher, clock: Clock) -> None:
        self._url = url
        self._ttl = ttl_s
        self._fetcher = keys
        self._clock = clock
        self._lock = threading.Lock()
        self._keys: dict[str, rsa.RSAPublicKey] = {}
        self._fetched_at: float | None = None
        self._failed_at: float | None = None

    def key_for(self, kid: str) -> rsa.RSAPublicKey | None:
        """The key of ``kid``; None when the (fresh) key set does not hold it. ``ApiError`` 503 when the
        keys are needed and cannot be fetched."""
        with self._lock:
            now = self._clock.now()
            age = None if self._fetched_at is None else now - self._fetched_at
            if age is None or age >= self._ttl:
                self._refresh(now)
            elif kid not in self._keys and age >= REFETCH_FLOOR_S:
                self._refresh(now, soft=True)
            return self._keys.get(kid)

    def _refresh(self, now: float, *, soft: bool = False) -> None:
        if self._failed_at is not None and now - self._failed_at < FAILURE_BACKOFF_S:
            self._fail_or_keep(soft=soft)
            return
        try:
            self._keys = parse_jwks(self._fetcher.fetch(self._url))
        except (OSError, ValueError) as exc:
            log.warning("hermes-access: signing keys unavailable (%s)", type(exc).__name__)
            self._failed_at = now
            self._fail_or_keep(soft=soft)
            return
        self._fetched_at = now
        self._failed_at = None

    def _fail_or_keep(self, *, soft: bool) -> None:
        if not soft and not self._keys:
            raise ApiError(503, "auth_unavailable", "signing keys are unavailable")
