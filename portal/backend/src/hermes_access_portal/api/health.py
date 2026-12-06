"""``GET /healthz``: no auth, no secrets, 200 even when the gateway is down."""

from __future__ import annotations

from fastapi import APIRouter

from hermes_access_portal.domain.wire import PortalHealth
from hermes_access_portal.services.proxy import ProxyService


def add_health_routes(router: APIRouter, proxy: ProxyService) -> None:
    """Add the container health route to ``router``."""

    @router.get("/healthz")
    async def get_healthz() -> PortalHealth:  # pyright: ignore[reportUnusedFunction]
        return await proxy.health()
