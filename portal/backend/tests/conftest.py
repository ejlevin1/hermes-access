"""Portal BFF fixtures: settings, fakes of every port, the app and an in-process ``httpx`` client."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
from fakes import FakeClock, FakeGateway, FakeGraph, FakeVerifier, MemoryLinksCache
from fastapi import FastAPI
from hermes_access_portal.app import create_app
from hermes_access_portal.domain.settings import Settings
from jwt_signer import ADMIN_AUD, PORTAL_AUD, TEAM_DOMAIN, JwtSigner

BASE_URL = "http://portal.example.com"
ZERO_UUID = "00000000-0000-0000-0000-000000000000"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="session")
def signer() -> JwtSigner:
    """One RSA key per session (key generation is slow)."""
    return JwtSigner()


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Fully configured synthetic settings (static and cache dirs under ``tmp_path``)."""
    static = tmp_path / "static"
    static.mkdir()
    return Settings(
        gateway_url="http://gateway.example.com:8642",
        portal_token="t" * 32,
        cf_team_domain=TEAM_DOMAIN,
        cf_portal_aud=PORTAL_AUD,
        cf_admin_aud=ADMIN_AUD,
        entra_tenant_id=ZERO_UUID,
        entra_client_id=ZERO_UUID,
        entra_client_secret="s" * 32,
        static_dir=static,
        cache_dir=tmp_path / "cache",
    )


@pytest.fixture
def gateway() -> FakeGateway:
    return FakeGateway()


@pytest.fixture
def graph() -> FakeGraph:
    return FakeGraph()


@pytest.fixture
def cache() -> MemoryLinksCache:
    return MemoryLinksCache()


@pytest.fixture
def verifier() -> FakeVerifier:
    return FakeVerifier()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def app(  # noqa: PLR0913, PLR0917 - pytest injects one fixture per port
    settings: Settings,
    gateway: FakeGateway,
    graph: FakeGraph,
    cache: MemoryLinksCache,
    verifier: FakeVerifier,
    clock: FakeClock,
) -> FastAPI:
    return create_app(settings, gateway=gateway, graph=graph, cache=cache, verifier=verifier, clock=clock)


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """The app over ``httpx.ASGITransport`` (no socket, no lifespan)."""
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE_URL) as http:
        yield http
