"""Passthrough to the plugin: forward the caller's JWT, return the plugin's status and body verbatim."""

from __future__ import annotations

import logging
from typing import Final

from hermes_access_portal.domain.records import GatewayReply, ProxyRequest
from hermes_access_portal.domain.wire import PortalHealth
from hermes_access_portal.ports import ClockPort, GatewayPort

logger = logging.getLogger(__name__)

MAX_BODY_BYTES: Final = 64 * 1024
"""Largest admin POST body the BFF forwards."""

HEALTH_CACHE_SECONDS: Final = 30.0
"""How long one gateway ``GET health`` answer is reused by ``/healthz``."""


class ProxyService:
    """Forwards BFF requests to the gateway; no JWT -> 401 ``jwt_invalid`` without a call."""

    def __init__(
        self, *, gateway: GatewayPort, clock: ClockPort, configured: bool, graph_configured: bool
    ) -> None:
        self._gateway = gateway
        self._clock = clock
        self._configured = configured
        self._graph_configured = graph_configured

    async def forward(self, request: ProxyRequest) -> GatewayReply:
        """The plugin's reply to ``request`` (401/403/.../503 verbatim; 502 ``gateway_unreachable``)."""
        raise NotImplementedError

    async def health(self) -> PortalHealth:
        """``/healthz``: gateway reachability (cached ``HEALTH_CACHE_SECONDS``), never raises."""
        raise NotImplementedError
