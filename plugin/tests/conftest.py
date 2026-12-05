"""Shared fixtures."""

from pathlib import Path

import pytest
from hermes_access_plugin.testing import World, make_settings


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(settings=make_settings(tmp_path, ("assistant",)))
