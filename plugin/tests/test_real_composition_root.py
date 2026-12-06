"""The REAL composition root (``wiring.real_deps`` and the ``register`` entry), not the fake harness.

v0.1.4 shipped without ``/access/v1``: ``real_deps()`` never set ``Deps.api``, so ``register_api_safely``
returned at once in production while every API test passed against ``testing.World``. These tests build the
production dependencies and go through the Hermes entry point.
"""

from __future__ import annotations

import asyncio
import dataclasses
import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from hermes_access_client.adapters.system_clock import SystemClock
from hermes_access_client.domain.api_settings import ApiSettings, CfAccessSettings
from hermes_access_plugin import __version__
from hermes_access_plugin.adapters.cf_access_verifier import CfAccessVerifier
from hermes_access_plugin.adapters.hermes_secrets import HermesSecretReader
from hermes_access_plugin.adapters.https_key_fetcher import HttpsKeyFetcher
from hermes_access_plugin.api.deps import ApiDeps
from hermes_access_plugin.api.routes import ROUTES
from hermes_access_plugin.runtime import Deps
from hermes_access_plugin.testing import World, fake_api_deps, make_settings
from hermes_access_plugin.wiring import real_deps

PLUGIN_DIR = Path(__file__).resolve().parents[1]
ENTRY = "hermes_access_real_root_entry"
CF = {"team_domain": "https://team.example.com", "portal_aud": "a" * 64, "admin_aud": "b" * 64}
ACCESS_CONFIG = """\
v: 1
store: {path: store.db}
snapshot:
  sinks: [{kind: file, path: snap.json}]
  source: {kind: file, path: snap.json}
inventory: {hermes_home: home}
tools: {profiles: []}
"""


class RecordingCtx:
    """A Hermes ``PluginContext`` slice that records tools and platform handlers."""

    def __init__(self, profile: str = "assistant") -> None:
        self.profile_name = profile
        self.tools: dict[str, Any] = {}
        self.handlers: dict[str, Any] = {}

    def register_tool(self, *, name: str, toolset: str, schema: Any, handler: Any, **kw: Any) -> None:
        self.tools[name] = (toolset, schema, handler, kw)

    def register_platform_handler(self, platform: str, factory: Any) -> None:
        self.handlers[platform] = factory


def _write_configs(tmp_path: Path, api_yaml: str | None) -> None:
    (tmp_path / "hermes-access-control.yaml").write_text(ACCESS_CONFIG, encoding="utf-8")
    if api_yaml is not None:
        (tmp_path / "hermes-access-api.yaml").write_text(api_yaml, encoding="utf-8")


def _env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HERMES_ACCESS_CONFIG", str(tmp_path / "hermes-access-control.yaml"))
    monkeypatch.setenv("HERMES_REAL_HOME", str(tmp_path))
    monkeypatch.delenv("HERMES_ACCESS_API_CONFIG", raising=False)
    monkeypatch.setenv("HERMES_ACCESS_PORTAL_TOKEN", "portal-token-value")


def _load_entry(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Load ``plugin/__init__.py`` the way Hermes does: as a package directory."""
    spec = importlib.util.spec_from_file_location(
        ENTRY, PLUGIN_DIR / "__init__.py", submodule_search_locations=[str(PLUGIN_DIR)]
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, ENTRY, module)
    spec.loader.exec_module(module)
    return module


def _api_yaml(*, enabled: bool) -> str:
    cf = "\n".join(f"  {k}: {v}" for k, v in CF.items())
    return f"v: 1\nenabled: {str(enabled).lower()}\ncf_access:\n{cf}\n"


# (a) real_deps wires the API with the production adapters


def test_real_deps_wires_the_api_with_production_adapters(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _env(monkeypatch, tmp_path)
    _write_configs(tmp_path, _api_yaml(enabled=True))
    api = real_deps().api
    assert isinstance(api, ApiDeps)
    assert isinstance(api.secrets, HermesSecretReader)
    assert isinstance(api.keys, HttpsKeyFetcher)
    assert isinstance(api.clock, SystemClock)
    assert api.version == __version__
    assert api.version != ApiDeps.__dataclass_fields__["version"].default
    settings = api.load_api_settings()
    assert isinstance(settings, ApiSettings)
    assert settings.enabled
    assert isinstance(api.build_verifier(settings), CfAccessVerifier)


def test_real_load_api_settings_is_none_when_the_file_is_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _env(monkeypatch, tmp_path)
    _write_configs(tmp_path, None)
    api = real_deps().api
    assert api is not None
    assert api.load_api_settings() is None


def test_real_load_api_settings_honours_the_env_override(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _env(monkeypatch, tmp_path)
    _write_configs(tmp_path, None)
    elsewhere = tmp_path / "other" / "api.yaml"
    elsewhere.parent.mkdir()
    elsewhere.write_text(_api_yaml(enabled=True), encoding="utf-8")
    monkeypatch.setenv("HERMES_ACCESS_API_CONFIG", str(elsewhere))
    api = real_deps().api
    assert api is not None
    settings = api.load_api_settings()
    assert settings is not None
    assert settings.cf_access == CfAccessSettings.model_validate(CF)


# (b) the Hermes entry point registers the routes through the real root


def _registered_paths(ctx: RecordingCtx) -> set[str]:
    app = web.Application()
    ctx.handlers["api_server"](app, object())
    return {r.resource.canonical for r in app.router.routes() if r.resource is not None}  # type: ignore[union-attr]


def test_register_entry_serves_access_v1_when_enabled(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _env(monkeypatch, tmp_path)
    _write_configs(tmp_path, _api_yaml(enabled=True))
    ctx = RecordingCtx()
    _load_entry(monkeypatch).register(ctx)
    assert list(ctx.handlers) == ["api_server"]
    paths = _registered_paths(ctx)
    assert {f"/access/v1/{path}" for _method, path in ROUTES} <= paths
    assert "/access/v1/health" in paths


def test_register_entry_health_answers_200(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _env(monkeypatch, tmp_path)
    _write_configs(tmp_path, _api_yaml(enabled=True))
    ctx = RecordingCtx()
    _load_entry(monkeypatch).register(ctx)
    app = web.Application()
    ctx.handlers["api_server"](app, object())

    async def main() -> tuple[int, Any]:
        async with TestClient(TestServer(app)) as client:
            resp = await client.get("/access/v1/health")
            return resp.status, await resp.json()

    status, body = asyncio.run(main())
    assert status == 200
    assert body == {"status": "ok", "api": "v1", "version": __version__, "configured": True}


@pytest.mark.parametrize("api_yaml", [None, _api_yaml(enabled=False)], ids=["missing", "disabled"])
def test_register_entry_serves_nothing_when_missing_or_disabled(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, api_yaml: str | None
) -> None:
    _env(monkeypatch, tmp_path)
    _write_configs(tmp_path, api_yaml)
    ctx = RecordingCtx()
    _load_entry(monkeypatch).register(ctx)
    assert ctx.handlers == {}


# (c) contract: whatever the fake harness wires, the real root wires too


def _defaulted(obj: object, cls: type) -> list[str]:
    """Names of the fields of dataclass ``obj`` that still hold their declared default."""
    return [
        f.name
        for f in dataclasses.fields(cls)
        if f.default is not dataclasses.MISSING and getattr(obj, f.name) == f.default
    ]


def test_real_deps_sets_every_field_the_fake_harness_sets(tmp_path: Path) -> None:
    fake = World(settings=make_settings(tmp_path, ("assistant",)), api=fake_api_deps()).deps()
    fake_set = {f.name for f in dataclasses.fields(Deps)} - set(_defaulted(fake, Deps))
    real = real_deps()
    left_default = fake_set & set(_defaulted(real, Deps))
    assert not left_default, (
        f"real_deps() leaves {sorted(left_default)} at the default the fake harness overrides"
    )


def test_real_api_deps_sets_every_defaulted_field(tmp_path: Path) -> None:
    real = real_deps().api
    assert real is not None
    assert not _defaulted(real, ApiDeps), "real_deps().api leaves a field at its placeholder default"
