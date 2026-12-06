"""The landing page: ``GET /api/me`` (provision + background self-sync) and ``GET /api/me/apps`` (cached)."""

from __future__ import annotations

import logging

from hermes_access_portal.domain.records import GatewayReply
from hermes_access_portal.ports import ClockPort, GatewayPort, LinksCachePort
from hermes_access_portal.services.sync import SyncService

logger = logging.getLogger(__name__)


class LandingService:
    """The caller's own view; ``my_apps`` falls back to the last-good cache with ``stale: true``."""

    def __init__(
        self, *, gateway: GatewayPort, cache: LinksCachePort, sync: SyncService, clock: ClockPort
    ) -> None:
        self._gateway = gateway
        self._cache = cache
        self._sync = sync
        self._clock = clock

    async def me(self, jwt: str | None) -> GatewayReply:
        """``GET me`` verbatim; on success schedules the caller's Entra self-sync in the background."""
        raise NotImplementedError

    async def my_apps(self, jwt: str | None) -> GatewayReply:
        """``GET me/apps`` as a ``PortalAppsResponse`` (cached + ``stale: true`` when the gateway is down)."""
        raise NotImplementedError
