"""LandingService on fakes: not-configured guard and unverified-JWT behaviour."""

from __future__ import annotations

import json

import pytest
from fakes import FakeClock, FakeGateway, FakeGraph, FakeVerifier, MemoryLinksCache
from hermes_access_portal.services.landing import LandingService
from hermes_access_portal.services.sync import SyncService


def _landing(gateway: FakeGateway, *, configured: bool) -> LandingService:
    clock = FakeClock()
    verifier = FakeVerifier()
    sync = SyncService(
        gateway=gateway, graph=FakeGraph(), verifier=verifier, clock=clock, interval_seconds=60
    )
    return LandingService(
        gateway=gateway, cache=MemoryLinksCache(), sync=sync, clock=clock, configured=configured
    )


@pytest.mark.anyio
async def test_landing_not_configured_is_503_without_a_call() -> None:
    gateway = FakeGateway()
    landing = _landing(gateway, configured=False)

    me = await landing.me("jwt")
    apps = await landing.my_apps("jwt")

    assert (me.status, apps.status) == (503, 503)
    assert json.loads(me.body)["error"]["code"] == "not_configured"
    assert gateway.calls == []


@pytest.mark.anyio
async def test_landing_no_jwt_is_401_without_a_call() -> None:
    gateway = FakeGateway()
    landing = _landing(gateway, configured=True)

    assert (await landing.me(None)).status == 401
    assert (await landing.my_apps(None)).status == 401
    assert gateway.calls == []
