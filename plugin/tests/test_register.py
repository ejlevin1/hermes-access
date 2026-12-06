import importlib.util
import logging
import sys
from pathlib import Path

import pytest
import yaml
from hermes_access_admin.domain.errors import StoreError
from hermes_access_client.domain.errors import ConfigError
from hermes_access_plugin.registration import register_tools
from hermes_access_plugin.testing import FakeCtx, World
from hermes_access_plugin.tools.catalog import TOOLS, TOOLSET
from hermes_access_plugin.wiring import real_deps

PLUGIN_DIR = Path(__file__).resolve().parents[1]


def test_listed_profile_gets_all_tools_with_valid_schemas(world: World) -> None:
    ctx = FakeCtx("assistant")
    register_tools(ctx, world.deps())
    assert len(ctx.tools) == 22
    for name, entry in ctx.tools.items():
        assert entry["toolset"] == TOOLSET
        schema = entry["schema"]
        assert schema["name"] == name
        assert schema["description"]
        assert schema["parameters"]["type"] == "object"
        if name != "access_default_roles":  # takes no arguments
            assert schema["parameters"]["properties"]
        assert callable(entry["handler"])


def test_write_schemas_require_reason_and_default_dry_run(world: World) -> None:
    ctx = FakeCtx("assistant")
    register_tools(ctx, world.deps())
    writes = [
        n
        for n in ctx.tools
        if n
        not in {
            "access_show",
            "access_list",
            "access_check",
            "access_audit",
            "access_impact",
            "access_users",
            "access_links",
            "access_default_roles",
        }
    ]
    assert len(writes) == 14
    for name in writes:
        params = ctx.tools[name]["schema"]["parameters"]
        assert "reason" in params["required"]
        assert params["properties"]["dry_run"]["default"] is True
        assert "approval" in ctx.tools[name]["schema"]["description"]


def test_unlisted_profile_registers_nothing_and_logs_info(
    world: World, caplog: pytest.LogCaptureFixture
) -> None:
    ctx = FakeCtx("guest-helper")
    with caplog.at_level(logging.INFO):
        register_tools(ctx, world.deps())
    assert ctx.tools == {}
    assert world.admin.calls == []
    assert [r.levelname for r in caplog.records] == ["INFO"]


def test_bad_config_registers_nothing_and_warns_once(world: World, caplog: pytest.LogCaptureFixture) -> None:
    world.settings = ConfigError("no config found")
    ctx = FakeCtx("assistant")
    with caplog.at_level(logging.INFO):
        register_tools(ctx, world.deps())
    assert ctx.tools == {}
    assert [r.levelname for r in caplog.records] == ["WARNING"]


def test_store_error_registers_nothing(world: World, caplog: pytest.LogCaptureFixture) -> None:
    def boom() -> None:
        raise StoreError("locked")

    world.admin.sync = boom  # type: ignore[method-assign]
    ctx = FakeCtx("assistant")
    with caplog.at_level(logging.WARNING):
        register_tools(ctx, world.deps())
    assert ctx.tools == {}
    assert len([r for r in caplog.records if r.levelname == "WARNING"]) == 1


@pytest.mark.parametrize(
    ("published", "store_gen", "republished"),
    [(None, None, True), (1, 3, True), (3, 3, False), (3, None, False)],
)
def test_sync_runs_and_republishes_only_when_behind(
    world: World, published: int | None, store_gen: int | None, republished: bool
) -> None:
    world.published = published
    world.admin.sync_generation = store_gen
    register_tools(FakeCtx("assistant"), world.deps())
    names = [c[0] for c in world.admin.calls]
    assert names[0] == "sync"
    assert ("publish" in names) is republished


def test_root_register_never_raises(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HERMES_ACCESS_CONFIG", str(tmp_path / "missing.yaml"))
    monkeypatch.setenv("HERMES_REAL_HOME", str(tmp_path))
    spec = importlib.util.spec_from_file_location(
        "hermes_access_root", PLUGIN_DIR / "__init__.py", submodule_search_locations=[str(PLUGIN_DIR)]
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "hermes_access_root", module)
    spec.loader.exec_module(module)
    ctx = FakeCtx("assistant")
    module.register(ctx)
    assert ctx.tools == {}


def test_plugin_yaml_lists_exactly_the_registered_tools(world: World) -> None:
    manifest = yaml.safe_load((PLUGIN_DIR / "plugin.yaml").read_text())
    ctx = FakeCtx("assistant")
    register_tools(ctx, world.deps())
    assert manifest["name"] == "hermes-access"
    assert manifest["manifest_version"] == 2
    assert manifest["kind"] == "standalone"
    assert manifest["hooks"] == manifest["provides_hooks"] == []
    assert sorted(manifest["provides_tools"]) == sorted(ctx.tools) == sorted(s.name for s in TOOLS)
    internal = [d for d in manifest["python_dependencies"] if d.startswith("hermes-access-")]
    version = manifest["version"]
    assert internal == [f"hermes-access-admin=={version}", f"hermes-access-client=={version}"]
    assert any(d.startswith("cryptography>=") for d in manifest["python_dependencies"])


def test_session_id_is_empty_outside_hermes() -> None:
    assert real_deps().session_id() == ""
