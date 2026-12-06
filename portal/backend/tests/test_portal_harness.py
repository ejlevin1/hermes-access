from __future__ import annotations

import pytest
from fakes import T0, FakeClock, FakeGateway, FakeGraph, FakeVerifier, MemoryLinksCache
from hermes_access_client.domain.access_api import MyAppsResponse
from hermes_access_portal.domain.errors import GatewayUnreachableError, GraphUnavailableError
from hermes_access_portal.domain.records import CachedLinks, GatewayReply, GraphUser, VerifiedIdentity
from hermes_access_portal.healthcheck import probe
from httpx import ConnectError, MockTransport, Request, Response


@pytest.mark.anyio
async def test_portal_fake_gateway_records_and_scripts() -> None:
    gateway = FakeGateway()
    created = GatewayReply(status=201, body=b'{"ok":true}')
    gateway.script("POST", "admin/changes", created, GatewayUnreachableError("down"))

    first = await gateway.forward("POST", "admin/changes", (("a", "1"),), b"{}", "jwt-1")
    with pytest.raises(GatewayUnreachableError):
        await gateway.forward("POST", "admin/changes", (), None, "jwt-1")
    third = await gateway.forward("POST", "admin/changes", (), None, "jwt-1")

    assert first == created
    assert third == gateway.default
    assert [c.path for c in gateway.calls] == ["admin/changes"] * 3
    assert gateway.calls[0].query == (("a", "1"),)


@pytest.mark.anyio
async def test_portal_fake_gateway_unreachable() -> None:
    gateway = FakeGateway(unreachable=True)

    with pytest.raises(GatewayUnreachableError):
        await gateway.health()
    assert gateway.health_calls == 1


@pytest.mark.anyio
async def test_portal_fake_graph_cache_verifier_clock() -> None:
    graph = FakeGraph()
    graph.add(GraphUser(email="alice@example.com", display_name="Alice"))
    assert await graph.groups_for(" Alice@Example.com ") is not None
    assert await graph.groups_for("bob@example.com") is None
    graph.unavailable = True
    with pytest.raises(GraphUnavailableError):
        await graph.groups_for("alice@example.com")

    cache = MemoryLinksCache()
    links = CachedLinks(apps=MyAppsResponse(), cached_at=T0)
    await cache.put("alice@example.com", links)
    assert await cache.get("alice@example.com") == links

    verifier = FakeVerifier()
    identity = VerifiedIdentity(email="alice@example.com", aud="portal", exp=T0)
    verifier.allow("jwt-a", identity)
    assert await verifier.verify("jwt-a") == identity
    assert await verifier.verify("jwt-b") is None

    clock = FakeClock()
    await clock.sleep(30)
    assert clock.sleeps == [30]
    assert (clock.now() - T0).total_seconds() == 30


def test_portal_healthcheck_exit_codes() -> None:
    def answer(status: int) -> MockTransport:
        return MockTransport(lambda request: Response(status))

    def refuse(request: Request) -> Response:
        raise ConnectError("refused", request=request)

    assert probe(transport=answer(200)) == 0
    assert probe(transport=answer(503)) == 1
    assert probe(transport=MockTransport(refuse)) == 1
