"""``GraphPort`` over httpx: an app-only Entra token, then the user's Graph ``transitiveMemberOf``."""

from __future__ import annotations

import asyncio
import logging
import random
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import Final, TypeVar
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from hermes_access_portal.domain.errors import GraphUnavailableError
from hermes_access_portal.domain.records import GraphGroup, GraphUser

logger = logging.getLogger(__name__)

GRAPH_TIMEOUT_SECONDS: Final = 10.0
MAX_TRIES: Final = 4
MAX_PAGES: Final = 50
TOKEN_MARGIN_SECONDS: Final = 60.0
MAX_RETRY_DELAY_SECONDS: Final = 30.0
RETRY_STATUSES: Final = frozenset({429, 503})
GRAPH_SCOPE: Final = "https://graph.microsoft.com/.default"
GROUPS_SELECT: Final = {"$select": "id,displayName"}

Sleep = Callable[[float], Awaitable[None]]
_T = TypeVar("_T")


@dataclass(frozen=True, slots=True)
class GraphCredentials:
    """The Entra app registration (the secret is hidden from ``repr``)."""

    tenant_id: str
    client_id: str
    client_secret: str = field(repr=False)
    graph_base_url: str = "https://graph.microsoft.com/v1.0"
    login_base_url: str = "https://login.microsoftonline.com"


class _Token(BaseModel):
    model_config = ConfigDict(extra="ignore")
    access_token: str
    expires_in: float = 3600.0


class _Group(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    displayName: str | None = None  # noqa: N815 - Graph's field name


class _GroupPage(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)
    value: list[_Group] = []
    next_link: str | None = Field(default=None, alias="@odata.nextLink")


class _DirUser(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    displayName: str | None = None  # noqa: N815 - Graph's field name


class _DirUsers(BaseModel):
    model_config = ConfigDict(extra="ignore")
    value: list[_DirUser] = []


class HttpGraph:
    """Reads a user's transitive group memberships; caches the app token until shortly before expiry."""

    def __init__(
        self, *, credentials: GraphCredentials, client: httpx.AsyncClient, sleep: Sleep = asyncio.sleep
    ) -> None:
        self._credentials = credentials
        self._client = client
        self._sleep = sleep
        self._token: str | None = None
        self._token_expires = 0.0

    async def groups_for(self, email: str) -> GraphUser | None:
        """The user and their groups, ``None`` for an unknown user; ``GraphUnavailableError`` on failure."""
        key = email.strip()
        groups = await self._groups(quote(key, safe="@"))
        if groups is not None:
            return GraphUser(email=key, display_name=None, groups=groups)
        found = await self._lookup_by_mail(key)
        if found is None:
            return None
        groups = await self._groups(quote(found.id, safe=""))
        if groups is None:
            return None
        return GraphUser(email=key, display_name=found.displayName, groups=groups)

    async def _groups(self, user_ref: str) -> tuple[GraphGroup, ...] | None:
        url: str | None = f"{self._base}/users/{user_ref}/transitiveMemberOf/microsoft.graph.group"
        params: dict[str, str] | None = GROUPS_SELECT
        found: list[GraphGroup] = []
        for _ in range(MAX_PAGES):
            if url is None:
                return tuple(found)
            response = await self._get(url, params)
            if response.status_code == HTTPStatus.NOT_FOUND:
                return None
            page = self._parse(_GroupPage.model_validate_json, response)
            found.extend(GraphGroup(id=g.id, name=g.displayName or g.id) for g in page.value)
            url, params = self._follow(page.next_link), None
        raise GraphUnavailableError("graph group listing has too many pages")

    def _follow(self, link: str | None) -> str | None:
        if link is None:
            return None
        if not link.startswith(self._base):
            raise GraphUnavailableError("graph returned a next link outside the graph host")
        return link

    async def _lookup_by_mail(self, email: str) -> _DirUser | None:
        literal = email.replace("'", "''")
        params = {"$filter": f"mail eq '{literal}'", "$select": "id,displayName"}
        response = await self._get(f"{self._base}/users", params)
        users = self._parse(_DirUsers.model_validate_json, response)
        return users.value[0] if users.value else None

    @property
    def _base(self) -> str:
        return self._credentials.graph_base_url.rstrip("/")

    @staticmethod
    def _parse(parse: Callable[[bytes], _T], response: httpx.Response) -> _T:
        if response.status_code >= HTTPStatus.BAD_REQUEST:
            raise GraphUnavailableError(f"graph answered {response.status_code}")
        try:
            return parse(response.content)
        except (ValidationError, ValueError) as exc:
            raise GraphUnavailableError("graph answered with an unexpected body") from exc

    async def _get(self, url: str, params: dict[str, str] | None) -> httpx.Response:
        token = await self._app_token()
        headers = {"Authorization": f"Bearer {token}"}
        response = await self._send("GET", url, headers=headers, params=params)
        if response.status_code == HTTPStatus.UNAUTHORIZED:
            self._token = None
        return response

    async def _app_token(self) -> str:
        if self._token is not None and time.monotonic() < self._token_expires:
            return self._token
        creds = self._credentials
        url = f"{creds.login_base_url.rstrip('/')}/{quote(creds.tenant_id, safe='')}/oauth2/v2.0/token"
        form = {
            "grant_type": "client_credentials",
            "client_id": creds.client_id,
            "client_secret": creds.client_secret,
            "scope": GRAPH_SCOPE,
        }
        response = await self._send("POST", url, data=form)
        token = self._parse(_Token.model_validate_json, response)
        self._token = token.access_token
        self._token_expires = time.monotonic() + max(token.expires_in - TOKEN_MARGIN_SECONDS, 0.0)
        return token.access_token

    async def _send(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, str] | None = None,
        data: dict[str, str] | None = None,
    ) -> httpx.Response:
        response: httpx.Response | None = None
        for attempt in range(MAX_TRIES):
            try:
                response = await self._client.request(
                    method, url, headers=headers, params=params, data=data, timeout=GRAPH_TIMEOUT_SECONDS
                )
            except httpx.HTTPError as exc:
                raise GraphUnavailableError(f"graph request failed: {type(exc).__name__}") from exc
            if response.status_code not in RETRY_STATUSES:
                return response
            if attempt < MAX_TRIES - 1:
                await self._sleep(_retry_delay(response, attempt))
        logger.warning("graph still throttled after %s tries", MAX_TRIES)
        raise GraphUnavailableError(f"graph answered {response.status_code if response else 'nothing'}")


def _retry_delay(response: httpx.Response, attempt: int) -> float:
    """``Retry-After`` seconds when given, else exponential backoff with jitter (capped)."""
    raw = response.headers.get("retry-after", "").strip()
    if raw.isdigit():
        return min(float(raw), MAX_RETRY_DELAY_SECONDS)
    backoff = float(2**attempt)
    return min(backoff + random.uniform(0.0, backoff / 2), MAX_RETRY_DELAY_SECONDS)
