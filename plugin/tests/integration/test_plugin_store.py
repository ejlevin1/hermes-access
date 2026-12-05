"""Plugin against the real admin service and store on a tmp config (only the Hermes ctx is fake)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from hermes_access_admin.app import build_admin
from hermes_access_client.adapters.system_clock import SystemClock
from hermes_access_client.app import build_source, load_settings, lookup_from_env
from hermes_access_client.domain.settings import AccessSettings
from hermes_access_plugin.registration import register_tools
from hermes_access_plugin.runtime import Deps
from hermes_access_plugin.testing import FakeCtx

pytestmark = pytest.mark.adapter

ASSIGN: dict[str, Any] = {
    "member": {"kind": "user", "id": "alice@example.com"},
    "parent": {"kind": "role", "id": "family"},
}


def _published(settings: AccessSettings) -> int | None:
    loaded = build_source(settings, SystemClock()).current()
    return None if loaded is None else loaded.snapshot.generation


@pytest.fixture
def config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("HERMES_ACCESS_CONFIG", raising=False)
    monkeypatch.setenv("HERMES_REAL_HOME", str(tmp_path / "real-home"))
    for sub in ("profiles/assistant", "profiles/household", "kanban/boards/main"):
        (tmp_path / "hermes" / sub).mkdir(parents=True)
    path = tmp_path / "etc" / "hermes-access-control.yaml"
    path.parent.mkdir()
    path.write_text(
        json.dumps(
            {
                "v": 1,
                "store": {"path": "store.db"},
                "snapshot": {
                    "sinks": [{"kind": "file", "path": "snap.json"}],
                    "source": {"kind": "file", "path": "snap.json"},
                },
                "inventory": {"hermes_home": "../hermes"},
                "tools": {"profiles": ["assistant"]},
            }
        )
    )
    return path


@pytest.fixture
def deps(config: Path) -> Deps:
    return Deps(
        load_settings=lambda: load_settings(lookup_from_env(config)),
        build_admin=build_admin,
        session_id=lambda: "sess-9",
        published_generation=_published,
    )


def _call(ctx: FakeCtx, tool: str, args: dict[str, Any]) -> dict[str, Any]:
    return json.loads(ctx.tools[tool]["handler"](args, task_id="t"))


def _audit_rows(deps: Deps) -> list[Any]:
    settings = deps.load_settings()
    return [row for row in build_admin(settings).audit(None, None) if row.actor.kind == "agent"]


def test_listed_profile_registers_tools_and_publishes(deps: Deps) -> None:
    ctx = FakeCtx("assistant")
    register_tools(ctx, deps)
    assert "access_assign" in ctx.tools
    assert _published(deps.load_settings()) is not None


def test_unlisted_profile_gets_no_tools(deps: Deps) -> None:
    ctx = FakeCtx("household")
    register_tools(ctx, deps)
    assert ctx.tools == {}


def test_dry_run_returns_impact_and_writes_nothing(deps: Deps) -> None:
    ctx = FakeCtx("assistant")
    register_tools(ctx, deps)
    before = build_admin(deps.load_settings()).list_entities("user")
    generation = _published(deps.load_settings())
    result = _call(ctx, "access_assign", {**ASSIGN, "reason": "dry look"})
    assert result["ok"] is True, result
    assert result["result"]["applied"] is False
    assert "impact" in result["result"]
    assert build_admin(deps.load_settings()).list_entities("user") == before
    assert _published(deps.load_settings()) == generation
    assert _audit_rows(deps) == []


def test_apply_writes_an_audit_row_with_the_agent_actor(deps: Deps) -> None:
    ctx = FakeCtx("assistant")
    register_tools(ctx, deps)
    result = _call(ctx, "access_assign", {**ASSIGN, "dry_run": False, "reason": "agent asked"})
    assert result["ok"] is True, result
    assert result["result"]["applied"] is True
    rows = _audit_rows(deps)
    assert len(rows) == 1
    assert (rows[0].actor.kind, rows[0].actor.name, rows[0].actor.session_id) == (
        "agent",
        "assistant",
        "sess-9",
    )
    assert rows[0].reason == "agent asked"
