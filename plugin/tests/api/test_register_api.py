"""``register_api``: the api_server factory is registered only for enabled settings."""

from __future__ import annotations

import logging
from typing import Any

import pytest
from aiohttp import web
from hermes_access_client.domain.api_settings import ApiSettings, CfAccessSettings
from hermes_access_plugin.api.app import register_api
from hermes_access_plugin.api.deps import ApiDeps
from hermes_access_plugin.testing import FakeClock, FakeKeyFetcher, FakeSecrets, FakeVerifier, World

CF = CfAccessSettings(team_domain="https://team.example.com", portal_aud="a" * 64, admin_aud="b" * 64)


class PlatformCtx:
    def __init__(self) -> None:
        self.handlers: dict[str, Any] = {}

    def register_platform_handler(self, platform: str, factory: Any) -> None:
        self.handlers[platform] = factory


def deps_for(settings: ApiSettings | None) -> ApiDeps:
    return ApiDeps(
        load_api_settings=lambda: settings,
        build_verifier=lambda _s: FakeVerifier(),
        secrets=FakeSecrets(),
        keys=FakeKeyFetcher(),
        clock=FakeClock(),
    )


@pytest.mark.parametrize("settings", [None, ApiSettings(enabled=False)])
def test_missing_or_disabled_settings_register_nothing(
    world: World, settings: ApiSettings | None, caplog: pytest.LogCaptureFixture
) -> None:
    world.api = deps_for(settings)
    ctx = PlatformCtx()
    with caplog.at_level(logging.INFO):
        register_api(ctx, world.deps())
    assert ctx.handlers == {}
    assert len([r for r in caplog.records if "/access/v1" in r.getMessage()]) == 1


def test_no_api_deps_registers_nothing(world: World) -> None:
    ctx = PlatformCtx()
    register_api(ctx, world.deps())
    assert ctx.handlers == {}


def test_enabled_settings_register_a_factory_that_adds_the_routes(world: World) -> None:
    world.api = deps_for(ApiSettings(enabled=True, cf_access=CF))
    ctx = PlatformCtx()
    register_api(ctx, world.deps())
    assert list(ctx.handlers) == ["api_server"]
    app = web.Application()
    ctx.handlers["api_server"](app, object())
    paths = {r.resource.canonical for r in app.router.routes() if r.resource is not None}  # type: ignore[union-attr]
    assert "/access/v1/health" in paths
    assert "/access/v1/admin/changes:preview" in paths
    assert "/access/v1/admin/users/{email}" in paths
    assert not any(p.startswith("/p/") for p in paths)


def test_a_ctx_without_platform_handlers_is_not_an_error(world: World) -> None:
    world.api = deps_for(ApiSettings(enabled=True, cf_access=CF))
    register_api(object(), world.deps())
