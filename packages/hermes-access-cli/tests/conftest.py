"""Shared fixtures: an in-memory ``AdminApi`` and a runtime that hands it to the commands."""

from pathlib import Path

import pytest
from hermes_access_cli.adapters.memory import MOMENT, InMemoryAdmin
from hermes_access_cli.domain.runtime import LoadedConfig, Runtime


@pytest.fixture
def admin() -> InMemoryAdmin:
    return InMemoryAdmin()


@pytest.fixture
def runtime(admin: InMemoryAdmin, tmp_path: Path) -> Runtime:
    def load(_path: Path | None) -> LoadedConfig:
        raise AssertionError("the fake runtime has no config file")

    def target(path: Path | None) -> Path:
        return path or tmp_path / "default" / "hermes-access-control.yaml"

    return Runtime(
        admin=lambda _path: admin,
        load_config=load,
        config_target=target,
        now=lambda: MOMENT,
        user=lambda: "op",
    )
