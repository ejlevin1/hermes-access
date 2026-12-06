"""``GatewayPort`` over httpx: ``<HERMES_ACCESS_GATEWAY_URL>/access/v1/...`` with a 5 s timeout."""

from __future__ import annotations

import logging
from typing import Final

import httpx

from hermes_access_portal.domain.records import GatewayReply, HttpMethod, QueryParams

logger = logging.getLogger(__name__)

GATEWAY_TIMEOUT_SECONDS: Final = 5.0
API_PREFIX: Final = "/access/v1/"


class HttpGateway:
    """Sends only ``X-Hermes-User-JWT`` and ``Authorization: Bearer <portal token>`` (no cookies)."""

    def __init__(self, *, base_url: str, token: str, client: httpx.AsyncClient) -> None:
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._client = client

    def __repr__(self) -> str:
        return f"HttpGateway(base_url={self._base_url!r})"

    async def forward(
        self, method: HttpMethod, path: str, query: QueryParams, body: bytes | None, jwt: str
    ) -> GatewayReply:
        """One request to the plugin; raises ``GatewayUnreachableError`` on connect error/timeout."""
        raise NotImplementedError

    async def health(self) -> GatewayReply:
        """``GET health``; raises ``GatewayUnreachableError`` on connect error/timeout."""
        raise NotImplementedError
