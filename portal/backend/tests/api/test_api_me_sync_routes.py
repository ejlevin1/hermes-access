"""``/api/me``, ``/api/me/apps`` (stale cache) and the admin sync routes through the real app."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import timedelta
from typing import TYPE_CHECKING

import httpx
import pytest
from fakes import T0, FakeClock, FakeGateway, FakeGraph, FakeVerifier, MemoryLinksCache
from hermes_access_client.domain.access_api import MyAppsResponse
from hermes_access_portal.domain.records import (
    CachedLinks,
    GatewayReply,
    GraphGroup,
    GraphUser,
    VerifiedIdentity,
)

if TYPE_CHECKING:
    from hermes_access_portal.domain.settings import Settings

PORTAL = {"Cf-Access-Jwt-Assertion": "portal-jwt-1"}
ADMIN = {"Cf-Access-Jwt-Assertion": "admin-jwt-1"}
ALICE = "alice@example.com"
ME_FIRST = json.dumps({"email": ALICE, "state": "active", "provisioned": True}).encode()
ME_AGAIN = json.dumps({"email": ALICE, "state": "active", "provisioned": False}).encode()
APPS = b'{"apps":[{"id":"example-app","title":"Example","url":"https://example.com/app"}]}'


def _alice() -> GraphUser:
    return GraphUser(email=ALICE, display_name="Alice", groups=(GraphGroup(id="g-1", name="Household"),))


async def _settle() -> None:
    for _ in range(5):
        await asyncio.sleep(0)


def _identity(clock: FakeClock, aud: str = "portal") -> VerifiedIdentity:
    return VerifiedIdentity(
        email="Alice@Example.com",
        aud="admin" if aud == "admin" else "portal",
        exp=clock.current + timedelta(hours=1),
    )


@pytest.mark.anyio
async def test_api_me_passes_the_plugin_reply_and_self_syncs_once_on_first_visit(
    client: httpx.AsyncClient, gateway: FakeGateway, graph: FakeGraph
) -> None:
    graph.add(_alice())
    gateway.script(
        "GET", "me", GatewayReply(status=200, body=ME_FIRST), GatewayReply(status=200, body=ME_AGAIN)
    )

    first = await client.get("/api/me", headers=PORTAL)
    await _settle()
    second = await client.get("/api/me", headers=PORTAL)
    await _settle()

    assert (first.status_code, first.content) == (200, ME_FIRST)
    assert second.content == ME_AGAIN
    posts = [c for c in gateway.calls if c.method == "POST"]
    assert [c.path for c in posts] == ["me/entra-groups"]
    assert posts[0].jwt == "portal-jwt-1"
    sent = json.loads(posts[0].body or b"{}")
    assert sent == {"display_name": "Alice", "groups": [{"id": "g-1", "name": "Household"}]}


@pytest.mark.anyio
async def test_api_me_still_200_when_graph_fails(
    client: httpx.AsyncClient, gateway: FakeGateway, graph: FakeGraph
) -> None:
    graph.unavailable = True
    gateway.script("GET", "me", GatewayReply(status=200, body=ME_FIRST))

    response = await client.get("/api/me", headers=PORTAL)
    await _settle()

    assert (response.status_code, response.content) == (200, ME_FIRST)
    assert [c for c in gateway.calls if c.method == "POST"] == []


@pytest.mark.anyio
async def test_api_me_still_200_when_the_self_sync_post_fails(
    client: httpx.AsyncClient, gateway: FakeGateway, graph: FakeGraph
) -> None:
    graph.add(_alice())
    gateway.script("GET", "me", GatewayReply(status=200, body=ME_FIRST))
    gateway.script("POST", "me/entra-groups", GatewayReply(status=503, body=b"{}"))

    response = await client.get("/api/me", headers=PORTAL)
    await _settle()

    assert response.status_code == 200


@pytest.mark.anyio
@pytest.mark.parametrize("status", [401, 403, 409, 429, 503])
async def test_api_me_error_statuses_pass_through_and_do_not_sync(
    client: httpx.AsyncClient, gateway: FakeGateway, graph: FakeGraph, status: int
) -> None:
    graph.add(_alice())
    gateway.default = GatewayReply(status=status, body=b'{"error":{"code":"user_disabled","message":"m"}}')

    response = await client.get("/api/me", headers=PORTAL)
    await _settle()

    assert response.status_code == status
    assert graph.calls == []


@pytest.mark.anyio
async def test_api_me_without_jwt_is_401_and_unreachable_is_502(
    client: httpx.AsyncClient, gateway: FakeGateway
) -> None:
    missing = await client.get("/api/me")
    gateway.unreachable = True
    down = await client.get("/api/me", headers=PORTAL)

    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "jwt_invalid"
    assert (down.status_code, down.json()["error"]["code"]) == (502, "gateway_unreachable")
    assert len(gateway.calls) == 1


@pytest.mark.anyio
async def test_api_my_apps_is_cached_per_verified_email_and_served_stale_when_down(
    client: httpx.AsyncClient,
    gateway: FakeGateway,
    verifier: FakeVerifier,
    cache: MemoryLinksCache,
    clock: FakeClock,
) -> None:
    verifier.allow("portal-jwt-1", _identity(clock))
    gateway.script("GET", "me/apps", GatewayReply(status=200, body=APPS))

    fresh = await client.get("/api/me/apps", headers=PORTAL)
    clock.advance(60)
    gateway.unreachable = True
    stale = await client.get("/api/me/apps", headers=PORTAL)

    assert fresh.json()["stale"] is False
    assert fresh.json()["apps"][0]["id"] == "example-app"
    assert list(cache.entries) == [ALICE]
    assert stale.status_code == 200
    assert stale.json()["stale"] is True
    assert stale.json()["apps"][0]["id"] == "example-app"
    assert stale.json()["cached_at"].startswith("2026-01-01T00:00:00")


@pytest.mark.anyio
async def test_api_my_apps_stale_also_on_plugin_5xx(
    client: httpx.AsyncClient,
    gateway: FakeGateway,
    verifier: FakeVerifier,
    cache: MemoryLinksCache,
    clock: FakeClock,
) -> None:
    verifier.allow("portal-jwt-1", _identity(clock))
    cache.entries[ALICE] = CachedLinks(apps=MyAppsResponse.model_validate_json(APPS), cached_at=T0)
    gateway.default = GatewayReply(status=503, body=b'{"error":{"code":"not_configured","message":"m"}}')

    response = await client.get("/api/me/apps", headers=PORTAL)

    assert (response.status_code, response.json()["stale"]) == (200, True)


@pytest.mark.anyio
async def test_api_my_apps_never_stale_for_an_unverified_jwt(
    client: httpx.AsyncClient, gateway: FakeGateway, cache: MemoryLinksCache
) -> None:
    cache.entries[ALICE] = CachedLinks(apps=MyAppsResponse.model_validate_json(APPS), cached_at=T0)
    gateway.unreachable = True

    response = await client.get("/api/me/apps", headers={"Cf-Access-Jwt-Assertion": "forged"})

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "gateway_unreachable"


@pytest.mark.anyio
async def test_api_my_apps_without_cache_and_5xx_returns_the_plugin_reply(
    client: httpx.AsyncClient, gateway: FakeGateway, verifier: FakeVerifier, clock: FakeClock
) -> None:
    verifier.allow("portal-jwt-1", _identity(clock))
    gateway.default = GatewayReply(status=503, body=b'{"error":{"code":"not_configured","message":"m"}}')

    response = await client.get("/api/me/apps", headers=PORTAL)

    assert (response.status_code, response.json()["error"]["code"]) == (503, "not_configured")


@pytest.mark.anyio
@pytest.mark.parametrize("status", [401, 403, 404, 429])
async def test_api_my_apps_client_errors_pass_through_and_do_not_use_the_cache(  # noqa: PLR0913, PLR0917 - one fixture per port
    client: httpx.AsyncClient,
    gateway: FakeGateway,
    verifier: FakeVerifier,
    cache: MemoryLinksCache,
    clock: FakeClock,
    status: int,
) -> None:
    verifier.allow("portal-jwt-1", _identity(clock))
    cache.entries[ALICE] = CachedLinks(apps=MyAppsResponse.model_validate_json(APPS), cached_at=T0)
    gateway.default = GatewayReply(status=status, body=b'{"error":{"code":"x","message":"m"}}')

    response = await client.get("/api/me/apps", headers=PORTAL)

    assert response.status_code == status


@pytest.mark.anyio
async def test_api_sync_entra_posts_batches_of_50_and_reports_the_result(
    client: httpx.AsyncClient, gateway: FakeGateway, graph: FakeGraph
) -> None:
    emails = [f"user{n}@example.com" for n in range(120)]
    for email in emails[:-1]:
        graph.add(GraphUser(email=email, display_name=None, groups=(GraphGroup(id="g-1", name="G"),)))

    response = await client.post("/admin/api/sync/entra", headers=ADMIN, json={"emails": emails})

    body = response.json()
    assert response.status_code == 200
    assert body["synced"] == 119
    assert body["skipped"] == [{"email": emails[-1], "reason": "not_in_directory"}]
    posts = [c for c in gateway.calls if c.path == "admin/sync/entra"]
    assert [len(json.loads(c.body or b"{}")["users"]) for c in posts] == [50, 50, 19]
    assert {c.jwt for c in posts} == {"admin-jwt-1"}


@pytest.mark.anyio
async def test_api_sync_entra_without_emails_syncs_every_non_disabled_user(
    client: httpx.AsyncClient, gateway: FakeGateway, graph: FakeGraph
) -> None:
    users = {
        "users": [{"email": ALICE, "state": "active"}, {"email": "bob@example.com", "state": "disabled"}]
    }
    gateway.script("GET", "admin/users", GatewayReply(status=200, body=json.dumps(users).encode()))
    graph.add(_alice())

    response = await client.post("/admin/api/sync/entra", headers=ADMIN)

    assert response.json()["synced"] == 1
    assert graph.calls == [ALICE]


@pytest.mark.anyio
async def test_api_sync_entra_plugin_403_passes_through_and_graph_failure_is_listed(
    client: httpx.AsyncClient, gateway: FakeGateway, graph: FakeGraph
) -> None:
    graph.add(_alice())
    gateway.script(
        "POST",
        "admin/sync/entra",
        GatewayReply(status=403, body=b'{"error":{"code":"admin_required","message":"m"}}'),
    )
    denied = await client.post("/admin/api/sync/entra", headers=ADMIN, json={"emails": [ALICE]})
    graph.unavailable = True
    failed = await client.post("/admin/api/sync/entra", headers=ADMIN, json={"emails": ["bob@example.com"]})

    assert (denied.status_code, denied.json()["error"]["code"]) == (403, "admin_required")
    assert failed.status_code == 200
    assert failed.json()["failed"] == [{"email": "bob@example.com", "reason": "graph_unavailable"}]


@pytest.mark.anyio
async def test_api_sync_entra_edge_cases(
    client: httpx.AsyncClient, gateway: FakeGateway, settings: Settings
) -> None:
    no_jwt = await client.post("/admin/api/sync/entra", json={})
    bad = await client.post("/admin/api/sync/entra", headers=ADMIN, content=b"[1]")
    gateway.unreachable = True
    down = await client.post("/admin/api/sync/entra", headers=ADMIN, json={})

    assert no_jwt.status_code == 401
    assert (bad.status_code, bad.json()["error"]["code"]) == (400, "bad_request")
    assert down.status_code == 502
    assert settings.graph_configured


@pytest.mark.anyio
async def test_api_sync_status_reflects_runs_and_admin_session(
    client: httpx.AsyncClient, graph: FakeGraph, verifier: FakeVerifier, clock: FakeClock
) -> None:
    graph.add(_alice())
    verifier.allow("admin-jwt-1", _identity(clock, "admin"))
    before = (await client.get("/admin/api/sync/status")).json()

    await client.post("/admin/api/sync/entra", headers=ADMIN, json={"emails": [ALICE]})
    after = (await client.get("/admin/api/sync/status")).json()

    assert before["admin_session"] is False
    assert before["interval_seconds"] == 21600
    assert before["last_run_at"] is None
    assert after["admin_session"] is True
    assert after["last_ok_at"].startswith("2026-01-01")
    assert after["last_error"] is None


@pytest.mark.anyio
async def test_api_never_logs_jwts_during_sync(
    client: httpx.AsyncClient, graph: FakeGraph, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    graph.unavailable = True

    await client.post("/admin/api/sync/entra", headers=ADMIN, json={"emails": [ALICE]})

    assert "admin-jwt-1" not in caplog.text
