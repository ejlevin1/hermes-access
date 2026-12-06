"""Fixtures of the compat lane: a scratch venv holding the published ``hermes-access-client==0.1.1``."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

PUBLISHED = "hermes-access-client==0.1.1"


@dataclass(frozen=True, slots=True)
class PublishedClient:
    """A scratch venv with the published client installed; ``run`` executes isolated Python in it."""

    python: Path

    def run(self, *args: str) -> str:
        """Run ``python -I <args>`` and return stdout (raises with stderr on failure)."""
        done = subprocess.run(
            [str(self.python), "-I", *args], capture_output=True, text=True, check=False, timeout=120
        )
        if done.returncode != 0:
            raise AssertionError(f"published client run failed ({done.returncode}): {done.stderr[-2000:]}")
        return done.stdout


@pytest.fixture(scope="session")
def published_client(tmp_path_factory: pytest.TempPathFactory) -> PublishedClient:
    """Install ``hermes-access-client==0.1.1`` from PyPI into a venv under a tmp dir."""
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv is not installed: cannot create the scratch venv for hermes-access-client 0.1.1")
    venv = tmp_path_factory.mktemp("published-venv") / "venv"
    subprocess.run([uv, "venv", "-q", str(venv)], check=True, capture_output=True, timeout=120)
    python = venv / "bin" / "python"
    subprocess.run(
        [uv, "pip", "install", "-q", "--python", str(python), PUBLISHED],
        check=True,
        capture_output=True,
        timeout=600,
    )
    return PublishedClient(python=python)
