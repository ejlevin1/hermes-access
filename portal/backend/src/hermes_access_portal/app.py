"""Composition root: the ONLY reader of ``os.environ``; builds settings, adapters, services and the app."""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import AsyncGenerator, Mapping
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from hermes_access_portal import portal_version
from hermes_access_portal.adapters.cf_jwt import CloudflareAccessConfig, CloudflareJwtVerifier
from hermes_access_portal.adapters.clock import SystemClock
from hermes_access_portal.adapters.file_cache import FileLinksCache
from hermes_access_portal.adapters.gateway_http import GATEWAY_TIMEOUT_SECONDS, HttpGateway
from hermes_access_portal.adapters.graph_http import GraphCredentials, HttpGraph
from hermes_access_portal.api.admin import add_admin_routes
from hermes_access_portal.api.health import add_health_routes
from hermes_access_portal.api.me import add_me_routes
from hermes_access_portal.api.static import StaticSite, add_fallback_routes
from hermes_access_portal.domain.settings import Settings
from hermes_access_portal.ports import ClockPort, GatewayPort, GraphPort, JwtVerifierPort, LinksCachePort
from hermes_access_portal.services.landing import LandingService
from hermes_access_portal.services.proxy import ProxyService
from hermes_access_portal.services.scheduler import SyncScheduler
from hermes_access_portal.services.sync import SyncService

logger = logging.getLogger(__name__)

__all__ = ["Settings", "build_from_env", "create_app", "settings_from_env"]


def settings_from_env(env: Mapping[str, str]) -> Settings:
    """``Settings`` from an environment mapping (see ``Settings.from_env``)."""
    return Settings.from_env(env)


def create_app(  # noqa: PLR0913 - the composition root takes every port by keyword
    settings: Settings,
    *,
    gateway: GatewayPort,
    graph: GraphPort,
    cache: LinksCachePort,
    verifier: JwtVerifierPort,
    clock: ClockPort,
) -> FastAPI:
    """The FastAPI app wired to the given ports (tests pass fakes, ``build_from_env`` the real adapters)."""
    sync = SyncService(
        gateway=gateway,
        graph=graph,
        verifier=verifier,
        clock=clock,
        interval_seconds=settings.sync_interval_seconds,
        graph_configured=settings.graph_configured,
    )
    proxy = ProxyService(
        gateway=gateway,
        clock=clock,
        configured=settings.gateway_configured,
        graph_configured=settings.graph_configured,
    )
    landing = LandingService(
        gateway=gateway,
        cache=cache,
        sync=sync,
        clock=clock,
        configured=settings.gateway_configured,
        logout_url=settings.logout_url,
    )
    if settings.logout_override_ignored:
        logger.warning("CF_ACCESS_LOGOUT_URL ignored: it must start with https://")
    scheduler = SyncScheduler(sync=sync, clock=clock, interval_seconds=settings.sync_interval_seconds)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        task: asyncio.Task[None] | None = None
        if settings.scheduler_enabled:
            logger.info("entra sync scheduler: every %ss", settings.sync_interval_seconds)
            task = asyncio.create_task(scheduler.run_forever())
        try:
            yield
        finally:
            scheduler.stop()
            if task is not None:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            await landing.drain()

    app = FastAPI(
        title="hermes-access portal",
        version=portal_version(),
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    # Routes go straight onto app.router (no include_router): app.routes stays a flat, inspectable table.
    add_health_routes(app.router, proxy)
    add_me_routes(app.router, landing)
    add_admin_routes(app.router, proxy, sync)
    add_fallback_routes(app.router, StaticSite(settings.static_dir))
    return app


def _graph_credentials(settings: Settings) -> GraphCredentials:
    return GraphCredentials(
        tenant_id=settings.entra_tenant_id or "",
        client_id=settings.entra_client_id or "",
        client_secret=settings.entra_client_secret or "",
        graph_base_url=settings.graph_base_url,
        login_base_url=settings.login_base_url,
    )


def build_from_env() -> FastAPI:
    """The production app from ``os.environ``; missing values degrade (503 / sync off), never crash."""
    settings = settings_from_env(os.environ)
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logger.info("portal settings: %r", settings)
    client = httpx.AsyncClient(timeout=GATEWAY_TIMEOUT_SECONDS, follow_redirects=False)
    clock = SystemClock()
    return create_app(
        settings,
        gateway=HttpGateway(
            base_url=settings.gateway_url or "", token=settings.portal_token or "", client=client
        ),
        graph=HttpGraph(credentials=_graph_credentials(settings), client=client),
        cache=FileLinksCache(settings.cache_dir),
        verifier=CloudflareJwtVerifier(
            config=CloudflareAccessConfig(
                team_domain=settings.cf_team_domain or "",
                portal_aud=settings.cf_portal_aud or "",
                admin_aud=settings.cf_admin_aud or "",
            ),
            client=client,
            clock=clock,
        ),
        clock=clock,
    )
