"""``/api/me`` and ``/api/me/apps``: the caller's own view."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response

from hermes_access_portal.api.http import jwt_of, reply_response
from hermes_access_portal.services.landing import LandingService


def add_me_routes(router: APIRouter, landing: LandingService) -> None:
    """Add the landing page routes (portal AUD) to ``router``."""

    @router.get("/api/me")
    async def get_me(request: Request) -> Response:  # pyright: ignore[reportUnusedFunction]
        return reply_response(await landing.me(jwt_of(request)))

    @router.get("/api/me/apps")
    async def get_my_apps(request: Request) -> Response:  # pyright: ignore[reportUnusedFunction]
        return reply_response(await landing.my_apps(jwt_of(request)))
