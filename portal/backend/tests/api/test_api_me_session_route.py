"""``GET /api/me/session``: the sign-out link, behind the same JWT gate as the other ``/api/me`` routes."""

from __future__ import annotations

import dataclasses
import logging
from datetime import timedelta
from typing import TYPE_CHECKING

import httpx
import pytest
from fakes import FakeClock, FakeGateway, FakeGraph, FakeVerifier, MemoryLinksCache
from hermes_access_portal.app import create_app
from hermes_access_portal.domain.records import VerifiedIdentity

if TYPE_CHECKING:
    from hermes_access_portal.domain.settings import Settings

HEADERS = {"Cf-Access-Jwt-Assertion": "portal-jwt-1"}
TEAM_LOGOUT = "https://team.example.com/cdn-cgi/access/logout"


def _client(settings: Settings, **changes: str | None) -> httpx.AsyncClient:
    clock = FakeClock()
    verifier = FakeVerifier()
    verifier.allow(
        "portal-jwt-1",
        VerifiedIdentity(email="alice@example.com", aud="portal", exp=clock.current + timedelta(hours=1)),
    )
    app = create_app(
        dataclasses.replace(settings, **changes),
        gateway=FakeGateway(),
        graph=FakeGraph(),
        cache=MemoryLinksCache(),
        verifier=verifier,
        clock=clock,
    )
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://portal.example.com")


async def _logout_url(settings: Settings, **changes: str | None) -> str:
    async with _client(settings, **changes) as http:
        response = await http.get("/api/me/session", headers=HEADERS)
    assert response.status_code == 200
    assert set(response.json()) == {"logout_url"}
    return response.json()["logout_url"]


@pytest.mark.anyio
async def test_api_session_defaults_to_the_team_domain_logout(settings: Settings) -> None:
    assert await _logout_url(settings, cf_team_domain="https://team.example.com") == TEAM_LOGOUT
    assert await _logout_url(settings, cf_team_domain="team.example.com") == TEAM_LOGOUT


@pytest.mark.anyio
async def test_api_session_uses_an_https_override(settings: Settings) -> None:
    url = await _logout_url(settings, cf_logout_url="https://sso.example.com/bye")

    assert url == "https://sso.example.com/bye"


@pytest.mark.anyio
async def test_api_session_ignores_a_non_https_override_and_warns(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        url = await _logout_url(
            settings, cf_team_domain="team.example.com", cf_logout_url="http://x.example.com"
        )

    assert url == TEAM_LOGOUT
    assert "CF_ACCESS_LOGOUT_URL ignored" in caplog.text


@pytest.mark.anyio
async def test_api_session_is_empty_when_unconfigured(settings: Settings) -> None:
    assert await _logout_url(settings, cf_team_domain=None, cf_logout_url=None) == ""


@pytest.mark.anyio
async def test_api_session_needs_a_verifying_jwt(client: httpx.AsyncClient) -> None:
    missing = await client.get("/api/me/session")
    bad = await client.get("/api/me/session", headers={"Cf-Access-Jwt-Assertion": "nope"})

    assert (missing.status_code, bad.status_code) == (401, 401)
    assert missing.json()["error"]["code"] == "jwt_invalid"
