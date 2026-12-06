"""``HermesSecretReader``: Hermes secret scope first, process env outside Hermes, never leaks."""

from __future__ import annotations

import logging
import sys
import types

import pytest
from hermes_access_plugin.adapters.hermes_secrets import HermesSecretReader

NAME = "HERMES_ACCESS_PORTAL_TOKEN"


def install_scope(monkeypatch: pytest.MonkeyPatch, getter: object) -> None:
    scope = types.ModuleType("agent.secret_scope")
    scope.get_secret = getter  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "agent", types.ModuleType("agent"))
    monkeypatch.setitem(sys.modules, "agent.secret_scope", scope)


def test_env_fallback_outside_hermes() -> None:
    assert HermesSecretReader({NAME: "s3cret"}).get(NAME) == "s3cret"
    assert HermesSecretReader({}).get(NAME) is None
    assert HermesSecretReader({NAME: ""}).get(NAME) is None


def test_secret_scope_wins_inside_hermes(monkeypatch: pytest.MonkeyPatch) -> None:
    install_scope(monkeypatch, lambda name: "from-scope" if name == NAME else None)  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
    assert HermesSecretReader({NAME: "from-env"}).get(NAME) == "from-scope"
    assert HermesSecretReader({}).get("OTHER") is None


def test_unscoped_error_means_not_configured_and_never_leaks(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    class UnscopedSecretError(RuntimeError):
        pass

    def getter(name: str) -> str:
        raise UnscopedSecretError(f"{name}=hunter2")

    install_scope(monkeypatch, getter)
    with caplog.at_level(logging.DEBUG):
        assert HermesSecretReader({NAME: "hunter2"}).get(NAME) is None
    assert "hunter2" not in caplog.text
