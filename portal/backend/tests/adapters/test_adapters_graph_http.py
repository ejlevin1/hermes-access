"""HttpGraph on ``httpx.MockTransport``: token cache, paging, 404 mail lookup, 429 backoff."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Final

import httpx
import pytest
from hermes_access_portal.adapters.graph_http import MAX_TRIES, GraphCredentials, HttpGraph
from hermes_access_portal.domain.errors import GraphUnavailableError
from hermes_access_portal.domain.records import GraphGroup

GRAPH: Final = "https://graph.example.com/v1.0"
LOGIN: Final = "https://login.example.com"
TENANT: Final = "00000000-0000-0000-0000-000000000000"
SECRET: Final = "s" * 32
Handler = Callable[[httpx.Request], httpx.Response]


class Recorder:
    """A Graph double: token endpoint + scripted Graph replies; records every request and sleep."""

    def __init__(self, graph: Handler) -> None:
        self.requests: list[httpx.Request] = []
        self.sleeps: list[float] = []
        self._graph = graph

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.host == "login.example.com":
            return httpx.Response(200, json={"access_token": "app-token", "expires_in": 3600})
        return self._graph(request)

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)

    def graph(self) -> tuple[HttpGraph, httpx.AsyncClient]:
        client = httpx.AsyncClient(transport=httpx.MockTransport(self.handler))
        creds = GraphCredentials(TENANT, "00000000-0000-0000-0000-000000000001", SECRET, GRAPH, LOGIN)
        return HttpGraph(credentials=creds, client=client, sleep=self.sleep), client

    @property
    def graph_calls(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.host == "graph.example.com"]


def _groups(*pairs: tuple[str, str]) -> list[dict[str, str]]:
    return [{"@odata.type": "#microsoft.graph.group", "id": i, "displayName": n} for i, n in pairs]


@pytest.mark.anyio
async def test_graph_lists_groups_with_an_app_token_and_follows_next_links() -> None:
    page2 = f"{GRAPH}/users/alice@example.com/transitiveMemberOf/microsoft.graph.group?$skiptoken=p2"

    def graph(request: httpx.Request) -> httpx.Response:
        if "skiptoken" in str(request.url):
            return httpx.Response(200, json={"value": _groups(("g-3", "Ops"))})
        return httpx.Response(
            200, json={"value": _groups(("g-1", "Household"), ("g-2", "Admins")), "@odata.nextLink": page2}
        )

    rec = Recorder(graph)
    adapter, client = rec.graph()

    user = await adapter.groups_for(" Alice@Example.com ")

    assert user is not None
    assert user.email == "Alice@Example.com"
    assert user.groups == (
        GraphGroup("g-1", "Household"),
        GraphGroup("g-2", "Admins"),
        GraphGroup("g-3", "Ops"),
    )
    first = rec.graph_calls[0]
    assert first.url.path == "/v1.0/users/Alice@Example.com/transitiveMemberOf/microsoft.graph.group"
    assert first.url.params["$select"] == "id,displayName"
    assert first.headers["authorization"] == "Bearer app-token"
    token_request = rec.requests[0]
    assert token_request.url.path == f"/{TENANT}/oauth2/v2.0/token"
    assert b"grant_type=client_credentials" in token_request.content
    await client.aclose()


@pytest.mark.anyio
async def test_graph_caches_the_app_token_between_calls() -> None:
    rec = Recorder(lambda _: httpx.Response(200, json={"value": []}))
    adapter, client = rec.graph()

    await adapter.groups_for("alice@example.com")
    await adapter.groups_for("bob@example.com")

    assert [r.url.host for r in rec.requests].count("login.example.com") == 1
    await client.aclose()


@pytest.mark.anyio
async def test_graph_404_looks_the_user_up_by_mail_then_by_id() -> None:
    def graph(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/users"):
            return httpx.Response(200, json={"value": [{"id": "obj-1", "displayName": "Alice A"}]})
        if "/users/obj-1/" in request.url.path:
            return httpx.Response(200, json={"value": _groups(("g-1", "Household"))})
        return httpx.Response(404, json={"error": {"code": "Request_ResourceNotFound"}})

    rec = Recorder(graph)
    adapter, client = rec.graph()

    user = await adapter.groups_for("o'brien@example.com")

    assert user is not None
    assert (user.display_name, user.groups) == ("Alice A", (GraphGroup("g-1", "Household"),))
    lookup = next(r for r in rec.graph_calls if r.url.path.endswith("/users"))
    assert lookup.url.params["$filter"] == "mail eq 'o''brien@example.com'"
    await client.aclose()


@pytest.mark.anyio
async def test_graph_unknown_user_is_none() -> None:
    def graph(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/users"):
            return httpx.Response(200, json={"value": []})
        return httpx.Response(404, json={})

    rec = Recorder(graph)
    adapter, client = rec.graph()

    assert await adapter.groups_for("nobody@example.com") is None
    await client.aclose()


@pytest.mark.anyio
async def test_graph_429_honours_retry_after_then_succeeds() -> None:
    answers = iter([429, 429, 200])

    def graph(request: httpx.Request) -> httpx.Response:
        status = next(answers)
        if status == 429:
            return httpx.Response(429, headers={"Retry-After": "7"})
        return httpx.Response(200, json={"value": _groups(("g-1", "G"))})

    rec = Recorder(graph)
    adapter, client = rec.graph()

    user = await adapter.groups_for("alice@example.com")

    assert user is not None and len(user.groups) == 1
    assert rec.sleeps == [7.0, 7.0]
    await client.aclose()


@pytest.mark.anyio
async def test_graph_503_without_retry_after_backs_off_with_jitter_and_gives_up_after_four_tries() -> None:
    rec = Recorder(lambda _: httpx.Response(503))
    adapter, client = rec.graph()

    with pytest.raises(GraphUnavailableError):
        await adapter.groups_for("alice@example.com")

    assert len(rec.graph_calls) == MAX_TRIES == 4
    assert len(rec.sleeps) == 3
    for attempt, slept in enumerate(rec.sleeps):
        assert 2**attempt <= slept <= 2**attempt * 1.5
    await client.aclose()


@pytest.mark.anyio
@pytest.mark.parametrize("status", [400, 401, 403, 500])
async def test_graph_other_errors_are_unavailable(status: int) -> None:
    rec = Recorder(lambda _: httpx.Response(status, json={}))
    adapter, client = rec.graph()

    with pytest.raises(GraphUnavailableError):
        await adapter.groups_for("alice@example.com")
    await client.aclose()


@pytest.mark.anyio
async def test_graph_transport_error_and_bad_body_are_unavailable() -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    rec = Recorder(boom)
    adapter, client = rec.graph()
    with pytest.raises(GraphUnavailableError):
        await adapter.groups_for("alice@example.com")

    rec2 = Recorder(lambda _: httpx.Response(200, content=b"<html>"))
    adapter2, client2 = rec2.graph()
    with pytest.raises(GraphUnavailableError):
        await adapter2.groups_for("alice@example.com")
    await client.aclose()
    await client2.aclose()


@pytest.mark.anyio
async def test_graph_refuses_a_next_link_on_another_host() -> None:
    def graph(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"value": [], "@odata.nextLink": "https://evil.example.net/x"})

    rec = Recorder(graph)
    adapter, client = rec.graph()

    with pytest.raises(GraphUnavailableError):
        await adapter.groups_for("alice@example.com")

    assert all(r.url.host != "evil.example.net" for r in rec.requests)
    await client.aclose()


@pytest.mark.anyio
async def test_graph_token_failure_is_unavailable_and_the_secret_is_never_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, content=json.dumps({"error": "invalid_client"}).encode())

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    creds = GraphCredentials(TENANT, "00000000-0000-0000-0000-000000000001", SECRET, GRAPH, LOGIN)
    adapter = HttpGraph(credentials=creds, client=client)
    caplog.set_level(logging.DEBUG)

    with pytest.raises(GraphUnavailableError) as raised:
        await adapter.groups_for("alice@example.com")

    assert SECRET not in caplog.text and SECRET not in str(raised.value) and SECRET not in repr(creds)
    await client.aclose()
