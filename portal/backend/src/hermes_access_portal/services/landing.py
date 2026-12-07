"""The landing page: ``GET /api/me`` (provision + background self-sync) and ``GET /api/me/apps`` (cached)."""

from __future__ import annotations

import asyncio
import logging

from hermes_access_client.domain.access_api import MeResponse, MyAppsResponse
from hermes_access_client.domain.ids import user_id
from pydantic import ValidationError

from hermes_access_portal.domain.errors import GatewayUnreachableError
from hermes_access_portal.domain.records import CachedLinks, GatewayReply
from hermes_access_portal.domain.wire import PortalAppsResponse, PortalSessionInfo
from hermes_access_portal.ports import ClockPort, GatewayPort, LinksCachePort
from hermes_access_portal.services.replies import jwt_invalid_reply, not_configured_reply, unreachable_reply
from hermes_access_portal.services.sync import SyncService

logger = logging.getLogger(__name__)

SERVER_ERROR = 500


class LandingService:
    """The caller's own view; ``my_apps`` falls back to the last-good cache with ``stale: true``."""

    def __init__(  # noqa: PLR0913 - keyword-only ports plus two flags
        self,
        *,
        gateway: GatewayPort,
        cache: LinksCachePort,
        sync: SyncService,
        clock: ClockPort,
        configured: bool = True,
        logout_url: str = "",
    ) -> None:
        self._gateway = gateway
        self._cache = cache
        self._sync = sync
        self._clock = clock
        self._configured = configured
        self._logout_url = logout_url
        self._tasks: set[asyncio.Task[None]] = set()

    async def drain(self) -> None:
        """Wait for the background self-syncs started so far (tests and shutdown)."""
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)

    async def _get(self, path: str, jwt: str) -> GatewayReply | None:
        """The plugin's reply, or ``None`` when the gateway did not answer."""
        try:
            return await self._gateway.forward("GET", path, (), None, jwt)
        except GatewayUnreachableError:
            return None

    def _refusal(self, jwt: str | None) -> GatewayReply | None:
        if not self._configured:
            return not_configured_reply()
        return jwt_invalid_reply() if jwt is None else None

    async def me(self, jwt: str | None) -> GatewayReply:
        """``GET me`` verbatim; on success schedules the caller's Entra self-sync in the background."""
        if (refused := self._refusal(jwt)) is not None or jwt is None:
            return refused or jwt_invalid_reply()
        reply = await self._get("me", jwt)
        if reply is None:
            return unreachable_reply()
        if reply.status == 200:  # noqa: PLR2004
            self._maybe_self_sync(reply, jwt)
        return reply

    def _maybe_self_sync(self, reply: GatewayReply, jwt: str) -> None:
        try:
            me = MeResponse.model_validate_json(reply.body)
        except ValidationError:
            return
        if me.state == "disabled" or not self._sync.self_sync_due(me.email, provisioned=me.provisioned):
            return
        task = asyncio.create_task(self._sync.self_sync(me.email, jwt))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def session(self, jwt: str | None) -> GatewayReply:
        """``GET /api/me/session``: 401 unless the JWT verifies locally, else the sign-out link."""
        if jwt is None or await self._sync.verify(jwt) is None:
            return jwt_invalid_reply()
        body = PortalSessionInfo(logout_url=self._logout_url)
        return GatewayReply(status=200, body=body.model_dump_json().encode())

    async def my_apps(self, jwt: str | None) -> GatewayReply:
        """``GET me/apps`` as a ``PortalAppsResponse`` (cached + ``stale: true`` when the gateway is down)."""
        if (refused := self._refusal(jwt)) is not None or jwt is None:
            return refused or jwt_invalid_reply()
        reply = await self._get("me/apps", jwt)
        if reply is not None and reply.status < SERVER_ERROR:
            return await self._fresh(reply, jwt)
        stale = await self._stale(jwt)
        if stale is not None:
            return stale
        return reply if reply is not None else unreachable_reply()

    async def _fresh(self, reply: GatewayReply, jwt: str) -> GatewayReply:
        if reply.status != 200:  # noqa: PLR2004
            return reply
        try:
            apps = MyAppsResponse.model_validate_json(reply.body)
        except ValidationError:
            return reply
        identity = await self._verified_email(jwt)
        if identity is not None:
            await self._cache.put(identity, CachedLinks(apps=apps, cached_at=self._clock.now()))
        return _apps_reply(PortalAppsResponse(apps=apps.apps))

    async def _stale(self, jwt: str) -> GatewayReply | None:
        email = await self._verified_email(jwt)
        if email is None:
            return None
        cached = await self._cache.get(email)
        if cached is None:
            return None
        body = PortalAppsResponse(apps=cached.apps.apps, stale=True, cached_at=cached.cached_at)
        return _apps_reply(body)

    async def _verified_email(self, jwt: str) -> str | None:
        identity = await self._sync.verify(jwt)
        return None if identity is None else user_id(identity.email)


def _apps_reply(body: PortalAppsResponse) -> GatewayReply:
    return GatewayReply(status=200, body=body.model_dump_json().encode())
