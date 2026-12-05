"""The client's public surface exists with the binding names (later lanes fill the stubs)."""

from __future__ import annotations

import inspect

import hermes_access_client
import pytest
from hermes_access_client.adapters.cf_identity_groups import CfIdentityGroupSource
from hermes_access_client.adapters.memory import FakeClock, MemorySnapshotSource, StaticGroupSource
from hermes_access_client.adapters.system_clock import SystemClock
from hermes_access_client.domain.errors import (
    ConfigError,
    ForbiddenEntityError,
    HermesAccessError,
    ManifestError,
    PolicyCompileError,
    SnapshotError,
)
from hermes_access_client.services.access_client import AccessClient

ROOT_EXPORTS = {
    "from_config",
    "AccessClient",
    "Request",
    "Decision",
    "EntityRef",
    "ActionRef",
    "Health",
    "HermesAccessError",
}


def test_root_exports() -> None:
    assert set(hermes_access_client.__all__) >= ROOT_EXPORTS
    for name in ROOT_EXPORTS:
        assert getattr(hermes_access_client, name) is not None


@pytest.mark.parametrize(
    "error", [ConfigError, SnapshotError, ForbiddenEntityError, PolicyCompileError, ManifestError]
)
def test_client_errors_share_one_base(error: type[HermesAccessError]) -> None:
    assert issubclass(error, HermesAccessError)


def test_from_config_signature() -> None:
    params = inspect.signature(hermes_access_client.from_config).parameters
    assert list(params) == ["path", "app"]
    assert params["path"].default is None
    assert params["app"].kind is inspect.Parameter.KEYWORD_ONLY


def test_access_client_methods_exist() -> None:
    for name in ("roles_of", "has_role", "is_authorized", "allowed", "health"):
        assert callable(getattr(AccessClient, name))
    assert isinstance(inspect.getattr_static(AccessClient, "generation"), property)


def test_system_clock_moves() -> None:
    assert SystemClock().now() > 0


def test_stubs_name_the_client_lane() -> None:
    calls = [
        lambda: CfIdentityGroupSource(team_domain="example.com"),
        lambda: MemorySnapshotSource().current(),
        lambda: StaticGroupSource({}).groups_for("t", 0.0),
        lambda: FakeClock().now(),
    ]
    for call in calls:
        with pytest.raises(NotImplementedError, match="client lane"):
            call()
