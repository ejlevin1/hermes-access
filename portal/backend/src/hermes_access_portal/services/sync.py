"""Entra sync: Graph groups -> the plugin (``POST admin/sync/entra``, ``POST me/entra-groups``)."""

from __future__ import annotations

import logging

from hermes_access_portal.domain.records import GatewayReply
from hermes_access_portal.domain.wire import PortalSyncRequest, PortalSyncStatus
from hermes_access_portal.ports import ClockPort, GatewayPort, GraphPort, JwtVerifierPort

logger = logging.getLogger(__name__)


class SyncService:
    """Runs admin and self syncs and keeps the status the admin UI shows."""

    def __init__(
        self,
        *,
        gateway: GatewayPort,
        graph: GraphPort,
        verifier: JwtVerifierPort,
        clock: ClockPort,
        interval_seconds: int,
    ) -> None:
        self._gateway = gateway
        self._graph = graph
        self._verifier = verifier
        self._clock = clock
        self._interval_seconds = interval_seconds

    async def sync_users(self, request: PortalSyncRequest, jwt: str | None) -> GatewayReply:
        """``POST /admin/api/sync/entra``: a ``PortalSyncResult`` (or an error) as a reply."""
        raise NotImplementedError

    async def self_sync(self, email: str, jwt: str) -> None:
        """Push the caller's own Graph groups to ``POST me/entra-groups``; logs, never raises."""
        raise NotImplementedError

    async def run_scheduled(self) -> None:
        """One background run over every non-disabled user (needs a remembered admin session)."""
        raise NotImplementedError

    def status(self) -> PortalSyncStatus:
        """``GET /admin/api/sync/status``."""
        raise NotImplementedError
