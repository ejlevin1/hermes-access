"""HttpGateway (MockTransport), SystemClock and FileLinksCache (tmp_path)."""

from __future__ import annotations

import logging
import stat
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import httpx
import pytest
from fakes import T0
from hermes_access_client.domain.access_api import AppLinkBody, MyAppsResponse
from hermes_access_portal.adapters.clock import SystemClock
from hermes_access_portal.adapters.file_cache import FileLinksCache
from hermes_access_portal.adapters.gateway_http import GATEWAY_TIMEOUT_SECONDS, HttpGateway
from hermes_access_portal.domain.errors import GatewayUnreachableError
from hermes_access_portal.domain.records import CachedLinks

if TYPE_CHECKING:
    from pathlib import Path

TOKEN = "t" * 32
JWT = "cf-jwt-1"


def _gateway(handler: httpx.MockTransport) -> tuple[HttpGateway, httpx.AsyncClient]:
    client = httpx.AsyncClient(transport=handler)
    return HttpGateway(base_url="http://gateway.example.com:8642/", token=TOKEN, client=client), client


@pytest.mark.anyio
async def test_gateway_sends_only_the_two_credentials_and_returns_the_reply_verbatim() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            409,
            content=b'{"error":{"code":"conflict"}}',
            headers={"content-type": "application/json; charset=utf-8", "set-cookie": "a=b"},
        )

    gateway, client = _gateway(httpx.MockTransport(handler))
    first = await gateway.forward("POST", "admin/changes:preview", (("x", "1"), ("x", "2")), b"{}", JWT)
    await gateway.forward("GET", "me", (), None, JWT)

    request = seen[0]
    assert str(request.url) == "http://gateway.example.com:8642/access/v1/admin/changes:preview?x=1&x=2"
    assert request.headers["authorization"] == f"Bearer {TOKEN}"
    assert request.headers["x-hermes-user-jwt"] == JWT
    assert request.content == b"{}"
    assert set(request.headers) <= {
        "host",
        "authorization",
        "x-hermes-user-jwt",
        "content-type",
        "content-length",
        "accept",
        "accept-encoding",
        "connection",
        "user-agent",
    }
    assert "cookie" not in seen[1].headers
    assert (first.status, first.body, first.content_type) == (
        409,
        b'{"error":{"code":"conflict"}}',
        "application/json",
    )
    await client.aclose()


@pytest.mark.anyio
async def test_gateway_escapes_the_path_and_health_has_no_jwt() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={})

    gateway, client = _gateway(httpx.MockTransport(handler))
    await gateway.forward("GET", "admin/users/a b%c@example.com", (), None, JWT)
    await gateway.health()

    assert seen[0].url.raw_path == b"/access/v1/admin/users/a%20b%25c@example.com"
    assert seen[1].url.path == "/access/v1/health"
    assert "x-hermes-user-jwt" not in seen[1].headers
    await client.aclose()


@pytest.mark.anyio
@pytest.mark.parametrize("error", [httpx.ConnectError("refused"), httpx.ReadTimeout("slow")])
async def test_gateway_connect_error_and_timeout_are_unreachable_and_never_logged_with_secrets(
    error: httpx.HTTPError, caplog: pytest.LogCaptureFixture
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error

    gateway, client = _gateway(httpx.MockTransport(handler))
    caplog.set_level(logging.DEBUG)

    with pytest.raises(GatewayUnreachableError):
        await gateway.forward("GET", "me", (), None, JWT)
    with pytest.raises(GatewayUnreachableError):
        await gateway.health()

    assert JWT not in caplog.text and TOKEN not in caplog.text
    assert TOKEN not in repr(gateway)
    await client.aclose()


@pytest.mark.anyio
async def test_gateway_uses_an_explicit_five_second_timeout() -> None:
    timeouts: list[object] = []

    def handler(request: httpx.Request) -> httpx.Response:
        timeouts.append(request.extensions["timeout"])
        return httpx.Response(200, json={})

    gateway, client = _gateway(httpx.MockTransport(handler))
    await gateway.forward("GET", "me", (), None, JWT)

    assert timeouts == [
        {
            "connect": GATEWAY_TIMEOUT_SECONDS,
            "read": GATEWAY_TIMEOUT_SECONDS,
            "write": GATEWAY_TIMEOUT_SECONDS,
            "pool": GATEWAY_TIMEOUT_SECONDS,
        }
    ]
    await client.aclose()


@pytest.mark.anyio
async def test_system_clock_is_utc_and_sleeps() -> None:
    clock = SystemClock()
    before = datetime.now(UTC)

    await clock.sleep(0)

    assert clock.now().tzinfo is not None
    assert before <= clock.now() <= before + timedelta(seconds=5)


def _links() -> CachedLinks:
    apps = MyAppsResponse(
        apps=(AppLinkBody(id="example-app", title="Example", url="https://example.com/app"),)
    )
    return CachedLinks(apps=apps, cached_at=T0)


@pytest.mark.anyio
async def test_file_cache_round_trips_per_normalised_email_with_0600(tmp_path: Path) -> None:
    cache = FileLinksCache(tmp_path / "cache")

    await cache.put("Alice@Example.com", _links())

    assert await cache.get(" alice@example.com") == _links()
    assert await cache.get("bob@example.com") is None
    files = list((tmp_path / "cache").iterdir())
    assert len(files) == 1
    assert stat.S_IMODE(files[0].stat().st_mode) == 0o600
    assert "alice" not in files[0].name


@pytest.mark.anyio
async def test_file_cache_put_replaces_atomically_and_leaves_no_temp_files(tmp_path: Path) -> None:
    cache = FileLinksCache(tmp_path)
    await cache.put("alice@example.com", _links())
    newer = CachedLinks(apps=MyAppsResponse(), cached_at=T0 + timedelta(hours=1))

    await cache.put("alice@example.com", newer)

    assert await cache.get("alice@example.com") == newer
    assert [p.suffix for p in tmp_path.iterdir()] == [".json"]


@pytest.mark.anyio
@pytest.mark.parametrize("garbage", [b"", b"not json", b'{"apps": 1}', b'{"apps":{"apps":[]}}'])
async def test_file_cache_corrupt_file_is_a_miss(tmp_path: Path, garbage: bytes) -> None:
    cache = FileLinksCache(tmp_path)
    await cache.put("alice@example.com", _links())
    (path,) = tmp_path.iterdir()
    path.write_bytes(garbage)

    assert await cache.get("alice@example.com") is None


@pytest.mark.anyio
async def test_file_cache_unwritable_directory_does_not_raise(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x")

    await FileLinksCache(blocker / "sub").put("alice@example.com", _links())

    assert await FileLinksCache(blocker / "sub").get("alice@example.com") is None
