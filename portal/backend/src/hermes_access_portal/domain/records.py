"""Internal records passed between the portal's layers (frozen, slotted, no I/O)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, TypeAlias

from hermes_access_client.domain.access_api import MyAppsResponse

HttpMethod: TypeAlias = Literal["GET", "POST"]
"""Methods the BFF forwards to the plugin."""

AudKind: TypeAlias = Literal["portal", "admin"]
"""Which Cloudflare Access application (AUD) a verified JWT belongs to."""

QueryParams: TypeAlias = tuple[tuple[str, str], ...]
"""Query string pairs in request order (repeated keys allowed)."""


@dataclass(frozen=True, slots=True)
class GatewayReply:
    """A plugin (or BFF) reply returned verbatim: status, raw body and its content type."""

    status: int
    body: bytes
    content_type: str = "application/json"


@dataclass(frozen=True, slots=True)
class ProxyRequest:
    """One BFF request to forward: ``path`` is relative to ``/access/v1/`` (e.g. ``admin/users``)."""

    method: HttpMethod
    path: str
    query: QueryParams = ()
    body: bytes | None = None
    jwt: str | None = None


@dataclass(frozen=True, slots=True)
class GraphGroup:
    """An Entra group as Microsoft Graph reports it."""

    id: str
    name: str


@dataclass(frozen=True, slots=True)
class GraphUser:
    """An Entra user and their (transitive) group memberships."""

    email: str
    display_name: str | None
    groups: tuple[GraphGroup, ...] = ()


@dataclass(frozen=True, slots=True)
class VerifiedIdentity:
    """A Cloudflare Access JWT that passed signature, issuer, audience and expiry checks."""

    email: str
    aud: AudKind
    exp: datetime


@dataclass(frozen=True, slots=True)
class CachedLinks:
    """The last good ``GET me/apps`` reply of one user and when it was fetched."""

    apps: MyAppsResponse
    cached_at: datetime
