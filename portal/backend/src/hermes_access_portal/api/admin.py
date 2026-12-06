"""``/admin/api/*``: passthrough to the plugin's ``admin/*`` routes, plus the BFF's Entra sync."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Final

from fastapi import APIRouter, Request, Response

from hermes_access_portal.api.http import error_response, jwt_of, proxy_request, reply_response
from hermes_access_portal.domain.records import HttpMethod
from hermes_access_portal.domain.wire import PortalSyncRequest, PortalSyncStatus
from hermes_access_portal.services.proxy import ProxyService
from hermes_access_portal.services.sync import SyncService

ADMIN_PREFIX: Final = "/admin/api"

PASSTHROUGH_GETS: Final[tuple[str, ...]] = (
    "users",
    "users/{email}",
    "roles",
    "groups",
    "policies",
    "apps",
    "links",
    "default-roles",
    "audit",
)
"""``GET /admin/api/<x>`` -> ``GET admin/<x>`` (``audit`` carries ``since``, ``who``, ``limit``)."""

PASSTHROUGH_POSTS: Final[tuple[str, ...]] = ("check", "changes:preview", "changes")
"""``POST /admin/api/<x>`` -> ``POST admin/<x>`` (body <= 64 KiB)."""

Endpoint = Callable[[Request], Awaitable[Response]]


def plugin_path_of(request: Request) -> str:
    """``/admin/api/users/x`` -> ``admin/users/x`` (the path relative to ``/access/v1/``)."""
    path: str = request.scope["path"]
    return "admin/" + path.removeprefix(ADMIN_PREFIX + "/")


def _passthrough(proxy: ProxyService, method: HttpMethod) -> Endpoint:
    async def endpoint(request: Request) -> Response:
        forwarded = await proxy_request(request, method=method, plugin_path=plugin_path_of(request))
        return reply_response(await proxy.forward(forwarded))

    return endpoint


def _add_sync_routes(router: APIRouter, sync: SyncService) -> None:
    @router.post(f"{ADMIN_PREFIX}/sync/entra")
    async def post_sync_entra(request: Request) -> Response:  # pyright: ignore[reportUnusedFunction]
        raw = await request.body()
        try:
            body = PortalSyncRequest.model_validate_json(raw or b"{}")
        except ValueError:
            return error_response(400, "bad_request", "body must be a PortalSyncRequest")
        return reply_response(await sync.sync_users(body, jwt_of(request)))

    @router.get(f"{ADMIN_PREFIX}/sync/status")
    async def get_sync_status() -> PortalSyncStatus:  # pyright: ignore[reportUnusedFunction]
        return sync.status()


def add_admin_routes(router: APIRouter, proxy: ProxyService, sync: SyncService) -> None:
    """Add the admin UI routes (admin AUD) to ``router``; the plugin authorises every call."""
    for path in PASSTHROUGH_GETS:
        router.add_api_route(f"{ADMIN_PREFIX}/{path}", _passthrough(proxy, "GET"), methods=["GET"])
    for path in PASSTHROUGH_POSTS:
        router.add_api_route(f"{ADMIN_PREFIX}/{path}", _passthrough(proxy, "POST"), methods=["POST"])
    _add_sync_routes(router, sync)
