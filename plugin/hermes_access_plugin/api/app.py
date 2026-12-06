"""``register_api``: composition root of the ``/access/v1`` API.

Called by ``registration.register_tools`` for every profile BEFORE the tools gate, inside its own try: a
failure logs one warning and the tools still register. Missing or disabled ``hermes-access-api.yaml``: no
routes, one log line.
"""

from __future__ import annotations

import logging
from typing import Protocol

from aiohttp import web
from hermes_access_client.domain.api_settings import ApiSettings

from ..runtime import Deps  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only
from .deps import ApiDeps
from .routes import ApiHandlers
from .service import AccessApiService

log = logging.getLogger(__name__)

PLATFORM: str = "api_server"


class PlatformCtx(Protocol):
    """The slice of Hermes' ``PluginContext`` the API uses."""

    def register_platform_handler(self, platform: str, factory: object) -> object:
        """Register ``factory(app, adapter)`` for a gateway platform."""
        ...


def register_api(ctx: object, deps: Deps) -> None:
    """Register the ``/access/v1`` routes on the gateway of ``ctx`` when the API is configured."""
    api = deps.api
    if api is None:
        return
    settings = api.load_api_settings()
    if settings is None or not settings.enabled:
        log.info("hermes-access: /access/v1 API is not configured or disabled; no routes registered")
        return
    handlers = _handlers(api, settings, deps)

    def factory(app: web.Application, _adapter: object = None) -> None:
        handlers.add_to(app)

    register = getattr(ctx, "register_platform_handler", None)
    if register is None:
        log.info("hermes-access: this Hermes has no platform handlers; /access/v1 API not registered")
        return
    register(PLATFORM, factory)
    log.info("hermes-access: /access/v1 API registered (routes need a gateway restart to change)")


def _handlers(api: ApiDeps, settings: ApiSettings, deps: Deps) -> ApiHandlers:
    def build_service() -> AccessApiService:
        return AccessApiService(deps.build_admin(deps.load_settings()))

    return ApiHandlers(api, settings, build_service)
