"""Fixtures."""

from pathlib import Path

import pytest
from gitrepo import Repo


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    """Fresh repo with one clean commit."""
    root = tmp_path / "repo"
    root.mkdir()
    (tmp_path / "patterns").write_text("# personal\n\nzebrafoo\n", encoding="utf-8")
    made = Repo(root=root, patterns=tmp_path / "patterns", home=tmp_path / "home")
    made.git("init", "-q", "-b", "main")
    made.commit("README.md", "hello")
    return made
