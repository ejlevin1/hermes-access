"""``GraphPort`` over httpx: an app-only Entra token, then the user's Graph ``transitiveMemberOf``."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import httpx

from hermes_access_portal.domain.records import GraphUser

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class GraphCredentials:
    """The Entra app registration (the secret is hidden from ``repr``)."""

    tenant_id: str
    client_id: str
    client_secret: str = field(repr=False)
    graph_base_url: str = "https://graph.microsoft.com/v1.0"
    login_base_url: str = "https://login.microsoftonline.com"


class HttpGraph:
    """Reads a user's transitive group memberships; caches the app token until shortly before expiry."""

    def __init__(self, *, credentials: GraphCredentials, client: httpx.AsyncClient) -> None:
        self._credentials = credentials
        self._client = client

    async def groups_for(self, email: str) -> GraphUser | None:
        """The user and their groups, ``None`` for an unknown user; ``GraphUnavailableError`` on failure."""
        raise NotImplementedError
