"""Passthrough to the plugin: forward the caller's JWT, return the plugin's status and body verbatim."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Final

from hermes_access_portal import portal_version
from hermes_access_portal.domain.errors import GatewayUnreachableError
from hermes_access_portal.domain.records import GatewayReply, ProxyRequest
from hermes_access_portal.domain.wire import GatewayState, PortalHealth
from hermes_access_portal.ports import ClockPort, GatewayPort
from hermes_access_portal.services.replies import (
    error_reply,
    jwt_invalid_reply,
    not_configured_reply,
    unreachable_reply,
)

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
        self._health: tuple[datetime, GatewayState] | None = None

    async def forward(self, request: ProxyRequest) -> GatewayReply:
        """The plugin's reply to ``request`` (401/403/.../503 verbatim; 502 ``gateway_unreachable``)."""
        if not self._configured:
            return not_configured_reply()
        if request.jwt is None:
            return jwt_invalid_reply()
        if request.body is not None and len(request.body) > MAX_BODY_BYTES:
            return error_reply(413, "bad_request", f"body is larger than {MAX_BODY_BYTES} bytes")
        try:
            reply = await self._gateway.forward(
                request.method, request.path, request.query, request.body, request.jwt
            )
        except GatewayUnreachableError:
            return unreachable_reply()
        logger.debug("proxied %s %s -> %s", request.method, request.path, reply.status)
        return reply

    async def health(self) -> PortalHealth:
        """``/healthz``: gateway reachability (cached ``HEALTH_CACHE_SECONDS``), never raises."""
        return PortalHealth(
            version=portal_version(),
            gateway=await self._gateway_state(),
            graph_configured=self._graph_configured,
        )

    async def _gateway_state(self) -> GatewayState:
        if not self._configured:
            return "unconfigured"
        now = self._clock.now()
        if self._health is not None and (now - self._health[0]).total_seconds() < HEALTH_CACHE_SECONDS:
            return self._health[1]
        state: GatewayState
        try:
            reply = await self._gateway.health()
            state = "reachable" if reply.status < 500 else "unreachable"  # noqa: PLR2004
        except GatewayUnreachableError:
            state = "unreachable"
        self._health = (now, state)
        return state
