"""``GET /healthz``: no auth, no secrets, 200 even when the gateway is down."""

from __future__ import annotations

from fastapi import APIRouter, Response

from hermes_access_portal.api.http import json_response
from hermes_access_portal.services.proxy import ProxyService


def add_health_routes(router: APIRouter, proxy: ProxyService) -> None:
    """Add the container health route to ``router``."""

    @router.get("/healthz")
    async def get_healthz() -> Response:  # pyright: ignore[reportUnusedFunction]
        return json_response(await proxy.health())
