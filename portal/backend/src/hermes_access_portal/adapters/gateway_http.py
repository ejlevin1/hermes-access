"""``GatewayPort`` over httpx: ``<HERMES_ACCESS_GATEWAY_URL>/access/v1/...`` with a 5 s timeout."""

from __future__ import annotations

import logging
from http.cookiejar import DefaultCookiePolicy
from typing import Final
from urllib.parse import quote

import httpx

from hermes_access_portal.domain.errors import GatewayUnreachableError
from hermes_access_portal.domain.records import GatewayReply, HttpMethod, QueryParams

logger = logging.getLogger(__name__)

GATEWAY_TIMEOUT_SECONDS: Final = 5.0
API_PREFIX: Final = "/access/v1/"
JSON_TYPE: Final = "application/json"


class HttpGateway:
    """Sends only ``X-Hermes-User-JWT`` and ``Authorization: Bearer <portal token>`` (no cookies)."""

    def __init__(self, *, base_url: str, token: str, client: httpx.AsyncClient) -> None:
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._client = client
        client.cookies.jar.set_policy(DefaultCookiePolicy(allowed_domains=[]))  # no cookie, ever

    def __repr__(self) -> str:
        return f"HttpGateway(base_url={self._base_url!r})"

    def _url(self, path: str) -> str:
        return f"{self._base_url}{API_PREFIX}{quote(path.lstrip('/'), safe='/:@')}"

    async def forward(
        self, method: HttpMethod, path: str, query: QueryParams, body: bytes | None, jwt: str
    ) -> GatewayReply:
        """One request to the plugin; raises ``GatewayUnreachableError`` on connect error/timeout."""
        headers = {"Authorization": f"Bearer {self._token}", "X-Hermes-User-JWT": jwt}
        if body is not None:
            headers["Content-Type"] = JSON_TYPE
        return await self._send(method, self._url(path), headers, query, body)

    async def health(self) -> GatewayReply:
        """``GET health``; raises ``GatewayUnreachableError`` on connect error/timeout."""
        headers = {"Authorization": f"Bearer {self._token}"}
        return await self._send("GET", self._url("health"), headers, (), None)

    async def _send(
        self, method: HttpMethod, url: str, headers: dict[str, str], query: QueryParams, body: bytes | None
    ) -> GatewayReply:
        try:
            response = await self._client.request(
                method,
                url,
                headers=headers,
                params=list(query),
                content=body,
                timeout=GATEWAY_TIMEOUT_SECONDS,
                follow_redirects=False,
            )
        except httpx.HTTPError as exc:
            logger.warning(
                "gateway %s %s failed: %s", method, url.removeprefix(self._base_url), type(exc).__name__
            )
            raise GatewayUnreachableError("gateway did not answer") from exc
        content_type = response.headers.get("content-type", JSON_TYPE).split(";")[0].strip() or JSON_TYPE
        logger.debug("gateway %s -> %s", method, response.status_code)
        return GatewayReply(status=response.status_code, body=response.content, content_type=content_type)
