"""Fixtures of the API tests."""

from __future__ import annotations

import pytest
from hermes_access_plugin.api.fakes import Signer, StubAdmin


@pytest.fixture(scope="session")
def signer() -> Signer:
    return Signer()


@pytest.fixture(scope="session")
def other_signer() -> Signer:
    return Signer()


@pytest.fixture
def stub_admin() -> StubAdmin:
    return StubAdmin()
