"""Smoke: the Hermes entry point imports against the workspace packages, which all sit at one version.

The v0.1.3 gateway outage logged ``hermes-access plugin not loaded: No module named
'hermes_access_client.domain.api_settings'``: the plugin's loose admin range (and admin's unpinned client)
let a stale lock keep client/admin 0.1.1 under plugin 0.1.3. ``register`` swallows that error, so these tests
import what it imports without the safety net and check the installed distributions are lockstep exact pins.
"""

import importlib
import importlib.util
import logging
import pkgutil
import re
import sys
from importlib.metadata import distribution, version
from pathlib import Path

import hermes_access_plugin
import pytest
from hermes_access_plugin.testing import FakeCtx

PLUGIN_DIR = Path(__file__).resolve().parents[1]
ENTRY = "hermes_access_smoke_entry"
INTERNAL = ("hermes-access-admin", "hermes-access-client")
_REQ_RE = re.compile(r"^([A-Za-z0-9._-]+)\s*([^;]*)")


def _load_entry(monkeypatch: pytest.MonkeyPatch) -> object:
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


def test_entry_point_imports_what_register_imports(monkeypatch: pytest.MonkeyPatch) -> None:
    entry = _load_entry(monkeypatch)
    assert callable(getattr(entry, "register", None))
    registration = importlib.import_module(f"{ENTRY}.hermes_access_plugin.registration")
    wiring = importlib.import_module(f"{ENTRY}.hermes_access_plugin.wiring")
    assert callable(registration.register_tools)
    assert callable(wiring.real_deps)


def test_every_plugin_module_imports() -> None:
    names = [
        info.name
        for info in pkgutil.walk_packages(hermes_access_plugin.__path__, f"{hermes_access_plugin.__name__}.")
    ]
    assert f"{hermes_access_plugin.__name__}.wiring" in names
    for name in names:
        importlib.import_module(name)


def test_register_logs_no_import_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("HERMES_ACCESS_CONFIG", str(tmp_path / "missing.yaml"))
    monkeypatch.setenv("HERMES_REAL_HOME", str(tmp_path))
    entry = _load_entry(monkeypatch)
    with caplog.at_level(logging.WARNING):
        entry.register(FakeCtx("assistant"))  # type: ignore[attr-defined]
    assert not [r for r in caplog.records if "No module named" in r.getMessage()]


def test_installed_packages_are_lockstep_exact_pins() -> None:
    plugin_version = version("hermes-access-plugin")
    for name in (*INTERNAL, "hermes-access-cli"):
        assert version(name) == plugin_version, name
    for dist_name in ("hermes-access-plugin", "hermes-access-admin", "hermes-access-cli"):
        requires = distribution(dist_name).requires or []
        for req in requires:
            match = _REQ_RE.match(req)
            assert match is not None
            if match.group(1).lower().startswith("hermes-access-"):
                assert match.group(2).replace(" ", "") == f"=={plugin_version}", (dist_name, req)
    plugin_requires = {
        m.group(1).lower()
        for r in distribution("hermes-access-plugin").requires or []
        if (m := _REQ_RE.match(r))
    }
    assert set(INTERNAL) <= plugin_requires
