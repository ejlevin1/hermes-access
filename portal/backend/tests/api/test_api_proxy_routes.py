"""Every passthrough row of the BFF routes table, through the real app on in-memory fakes."""

from __future__ import annotations

import logging
from dataclasses import replace
from typing import TYPE_CHECKING

import httpx
import pytest
from fakes import FakeClock, FakeGateway, FakeGraph, FakeVerifier, MemoryLinksCache
from hermes_access_portal.app import create_app
from hermes_access_portal.domain.records import GatewayReply

if TYPE_CHECKING:
    from hermes_access_portal.domain.settings import Settings

JWT = "admin-jwt-1"
HEADERS = {"Cf-Access-Jwt-Assertion": JWT}
GETS = {
    "/admin/api/users": "admin/users",
    "/admin/api/users/alice@example.com": "admin/users/alice@example.com",
    "/admin/api/roles": "admin/roles",
    "/admin/api/groups": "admin/groups",
    "/admin/api/policies": "admin/policies",
    "/admin/api/apps": "admin/apps",
    "/admin/api/links": "admin/links",
    "/admin/api/default-roles": "admin/default-roles",
    "/admin/api/audit": "admin/audit",
}
POSTS = {
    "/admin/api/check": "admin/check",
    "/admin/api/changes:preview": "admin/changes:preview",
    "/admin/api/changes": "admin/changes",
}
STATUSES = [200, 401, 403, 404, 409, 413, 422, 429, 503]


@pytest.mark.anyio
@pytest.mark.parametrize("url", list(GETS))
async def test_api_admin_get_forwards_jwt_to_the_plugin_path(
    client: httpx.AsyncClient, gateway: FakeGateway, url: str
) -> None:
    response = await client.get(url, headers=HEADERS)

    assert response.status_code == 200
    call = gateway.calls[0]
    assert (call.method, call.path, call.jwt, call.body) == ("GET", GETS[url], JWT, None)


@pytest.mark.anyio
@pytest.mark.parametrize("url", list(POSTS))
async def test_api_admin_post_forwards_body_and_jwt(
    client: httpx.AsyncClient, gateway: FakeGateway, url: str
) -> None:
    response = await client.post(url, headers=HEADERS, content=b'{"a":1}')

    assert response.status_code == 200
    call = gateway.calls[0]
    assert (call.method, call.path, call.jwt, call.body) == ("POST", POSTS[url], JWT, b'{"a":1}')


@pytest.mark.anyio
@pytest.mark.parametrize("status", STATUSES)
async def test_api_plugin_status_and_body_pass_through_verbatim(
    client: httpx.AsyncClient, gateway: FakeGateway, status: int
) -> None:
    body = b'{"error":{"code":"x_from_plugin","message":"m"}}'
    gateway.default = GatewayReply(status=status, body=body)

    response = await client.get("/admin/api/roles", headers=HEADERS)

    assert (response.status_code, response.content) == (status, body)


@pytest.mark.anyio
@pytest.mark.parametrize("url", [*GETS, *POSTS])
async def test_api_admin_without_jwt_is_401_and_makes_no_call(
    client: httpx.AsyncClient, gateway: FakeGateway, url: str
) -> None:
    response = await client.request("POST" if url in POSTS else "GET", url)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "jwt_invalid"
    assert gateway.calls == []


@pytest.mark.anyio
async def test_api_blank_jwt_header_counts_as_missing(
    client: httpx.AsyncClient, gateway: FakeGateway
) -> None:
    response = await client.get("/admin/api/roles", headers={"Cf-Access-Jwt-Assertion": "  "})

    assert response.status_code == 401
    assert gateway.calls == []


@pytest.mark.anyio
async def test_api_unreachable_gateway_is_502(client: httpx.AsyncClient, gateway: FakeGateway) -> None:
    gateway.unreachable = True

    response = await client.get("/admin/api/roles", headers=HEADERS)

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "gateway_unreachable"


@pytest.mark.anyio
async def test_api_post_body_over_64_kib_is_413_without_a_call(
    client: httpx.AsyncClient, gateway: FakeGateway
) -> None:
    ok = await client.post("/admin/api/check", headers=HEADERS, content=b"x" * 65536)
    big = await client.post("/admin/api/check", headers=HEADERS, content=b"x" * 65537)

    assert (ok.status_code, big.status_code) == (200, 413)
    assert len(gateway.calls) == 1


@pytest.mark.anyio
async def test_api_audit_query_is_copied(client: httpx.AsyncClient, gateway: FakeGateway) -> None:
    await client.get(
        "/admin/api/audit?since=2026-01-01T00:00:00Z&who=alice@example.com&limit=5", headers=HEADERS
    )

    assert gateway.calls[0].query == (
        ("since", "2026-01-01T00:00:00Z"),
        ("who", "alice@example.com"),
        ("limit", "5"),
    )


@pytest.mark.anyio
async def test_api_email_segment_is_decoded_once_and_dot_segments_are_refused(
    client: httpx.AsyncClient, gateway: FakeGateway
) -> None:
    encoded = await client.get("/admin/api/users/bob%40example.com", headers=HEADERS)
    dots = await client.get("/admin/api/users/%2E%2E", headers=HEADERS)
    slash = await client.get("/admin/api/users/a%2Fb", headers=HEADERS)

    assert encoded.status_code == 200
    assert [c.path for c in gateway.calls] == ["admin/users/bob@example.com"]
    assert (dots.status_code, slash.status_code) == (404, 404)


@pytest.mark.anyio
async def test_api_unconfigured_gateway_is_503_and_health_unconfigured(
    settings: Settings, graph: FakeGraph, cache: MemoryLinksCache, verifier: FakeVerifier, clock: FakeClock
) -> None:
    gateway = FakeGateway()
    app = create_app(
        replace(settings, gateway_url=None),
        gateway=gateway,
        graph=graph,
        cache=cache,
        verifier=verifier,
        clock=clock,
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://p.example.com"
    ) as http:
        denied = await http.get("/admin/api/roles", headers=HEADERS)
        health = await http.get("/healthz")

    assert denied.status_code == 503
    assert denied.json()["error"]["code"] == "not_configured"
    assert health.status_code == 200
    assert health.json()["gateway"] == "unconfigured"
    assert gateway.calls == [] and gateway.health_calls == 0


@pytest.mark.anyio
async def test_api_healthz_reports_gateway_state_and_caches_30s(
    client: httpx.AsyncClient, gateway: FakeGateway, clock: FakeClock
) -> None:
    first = await client.get("/healthz")
    await client.get("/healthz")
    clock.advance(31)
    gateway.unreachable = True
    later = await client.get("/healthz")

    assert first.json()["gateway"] == "reachable"
    assert later.status_code == 200
    assert later.json()["gateway"] == "unreachable"
    assert gateway.health_calls == 2


@pytest.mark.anyio
async def test_api_replies_carry_security_headers(client: httpx.AsyncClient) -> None:
    for response in (
        await client.get("/healthz"),
        await client.get("/admin/api/roles"),
        await client.get("/api/x"),
    ):
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["referrer-policy"] == "same-origin"
        assert response.headers["cache-control"] == "no-store"


@pytest.mark.anyio
async def test_api_never_logs_the_token_or_the_jwt(
    client: httpx.AsyncClient, gateway: FakeGateway, settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    gateway.unreachable = True

    await client.get("/admin/api/roles", headers=HEADERS)
    await client.get("/healthz")

    assert JWT not in caplog.text
    assert (settings.portal_token or "never") not in caplog.text
