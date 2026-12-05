"""``CfAccessIdentityGroups``: verified Entra group GUIDs from the Cloudflare Access identity endpoint.

GET ``<team domain>/cdn-cgi/access/get-identity`` with the ``CF_Authorization`` cookie;
keep only ``groups[].id`` values that are GUIDs (lower-cased, deduplicated, at most 200). Answers are
cached per token hash (the token itself is never stored or logged): success for
``min(600 s, token exp)``, failure for 30 s, at most 256 entries. Any failure is ``GroupLookup.unknown``
with a reason (never an exception);
"unknown" is distinct from "known, no groups".
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
from dataclasses import dataclass

from hermes_access_client.domain.decision import GroupLookup
from hermes_access_client.domain.errors import ConfigError
from hermes_access_client.ports import Clock, IdentityFetch, IdentityFetchError

log = logging.getLogger(__name__)

TEAM_DOMAIN_RE = re.compile(r"^https://[a-z0-9-]+\.cloudflareaccess\.com$")
IDENTITY_PATH = "/cdn-cgi/access/get-identity"
TIMEOUT_S = 5.0
MAX_BODY_BYTES = 256 * 1024
SUCCESS_TTL_S = 600.0
FAILURE_TTL_S = 30.0
MAX_ENTRIES = 256
MAX_GROUPS = 200

_JWT_RE = re.compile(r"^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$")
_GUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


@dataclass(frozen=True, slots=True, kw_only=True)
class _Entry:
    expires_at: float
    lookup: GroupLookup


def _parse_groups(body: bytes) -> GroupLookup:
    """GUID group ids of an identity document, or unknown when it is not one."""
    try:
        doc: object = json.loads(body)
    except ValueError:
        return GroupLookup.unknown("identity response is not JSON")
    if not isinstance(doc, dict):
        return GroupLookup.unknown("identity response is not an object")
    if "err" in doc:
        return GroupLookup.unknown("identity response reports an error")
    raw: object = doc.get("groups", [])  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    if not isinstance(raw, list):
        return GroupLookup.unknown("identity groups is not a list")
    found: dict[str, None] = {}
    for item in raw:  # pyright: ignore[reportUnknownVariableType]
        if not isinstance(item, dict):
            continue
        gid: object = item.get("id")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        if isinstance(gid, str) and _GUID_RE.fullmatch(gid):
            found[gid.lower()] = None
        if len(found) >= MAX_GROUPS:
            break
    return GroupLookup.known(frozenset(found))


class CfAccessIdentityGroups:
    """``GroupSource`` over the Cloudflare Access identity endpoint of one team domain."""

    def __init__(self, *, team_domain: str, fetch: IdentityFetch, clock: Clock) -> None:
        if not TEAM_DOMAIN_RE.fullmatch(team_domain):
            raise ConfigError("team domain must be an https://<team> Cloudflare Access domain")
        self._url = team_domain + IDENTITY_PATH
        self._fetch = fetch
        self._clock = clock
        self._cache: dict[str, _Entry] = {}
        self._lock = threading.Lock()

    def groups_for(self, token: str, exp: float) -> GroupLookup:
        """Groups of the token's user; unknown (never an exception) on any failure."""
        try:
            return self._groups_for(token, exp)
        except Exception as exc:
            log.warning("identity lookup failed unexpectedly: %s", type(exc).__name__)
            return GroupLookup.unknown(f"identity lookup failed: {type(exc).__name__}")

    def _groups_for(self, token: str, exp: float) -> GroupLookup:
        if not _JWT_RE.fullmatch(token):
            return GroupLookup.unknown("token is not a JWT")
        now = self._clock.now()
        if exp <= now:
            return GroupLookup.unknown("token expired")
        key = hashlib.sha256(token.encode()).hexdigest()
        with self._lock:
            entry = self._cache.get(key)
        if entry is not None and entry.expires_at > now:
            return entry.lookup
        lookup = self._fetch_groups(token)
        ttl = min(SUCCESS_TTL_S if lookup.ok else FAILURE_TTL_S, exp - now)
        self._store(key, _Entry(expires_at=now + ttl, lookup=lookup), now)
        return lookup

    def _fetch_groups(self, token: str) -> GroupLookup:
        headers = {"Cookie": f"CF_Authorization={token}", "Accept": "application/json"}
        try:
            body = self._fetch.get(self._url, headers=headers, timeout_s=TIMEOUT_S, max_bytes=MAX_BODY_BYTES)
        except IdentityFetchError as exc:
            return GroupLookup.unknown(f"identity fetch failed: {exc}")
        return _parse_groups(body)

    def _store(self, key: str, entry: _Entry, now: float) -> None:
        with self._lock:
            if key not in self._cache and len(self._cache) >= MAX_ENTRIES:
                self._cache = {k: e for k, e in self._cache.items() if e.expires_at > now}
                if len(self._cache) >= MAX_ENTRIES:
                    soonest = min(self._cache, key=lambda k: self._cache[k].expires_at)
                    del self._cache[soonest]
            self._cache[key] = entry
