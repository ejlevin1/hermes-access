"""The shipped examples validate with the CLI, and every repo-file link in README/docs resolves."""

import re
import shutil
from pathlib import Path

import pytest
from hermes_access_cli.cli.main import app
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[3]
LINK = re.compile(r"\]\(([^)\s]+)\)")
EXAMPLE_CONFIG = ROOT / "examples" / "hermes-access-control.example.yaml"


def test_example_config_validates(tmp_path: Path) -> None:
    config = tmp_path / "hermes-access-control.yaml"
    shutil.copy(EXAMPLE_CONFIG, config)
    config.chmod(0o600)
    result = CliRunner().invoke(app, ["validate", "config", str(config)])
    assert result.exit_code == 0, result.output


def test_example_manifest_validates_offline() -> None:
    manifest = ROOT / "examples" / "manifests" / "example-app.json"
    result = CliRunner().invoke(app, ["validate", "manifest", str(manifest), "--offline"])
    assert result.exit_code == 0, result.output


def test_example_config_uses_relative_paths_only() -> None:
    text = EXAMPLE_CONFIG.read_text(encoding="utf-8")
    assert "path: ./data/access.db" in text
    assert not re.search(r"path:\s*/", text)


def _markdown_files() -> list[Path]:
    docs = sorted((ROOT / "docs").glob("*.md"))
    return [ROOT / "README.md", *docs, *sorted(ROOT.glob("packages/*/README.md"))]


@pytest.mark.parametrize("doc", _markdown_files(), ids=lambda p: str(p.relative_to(ROOT)))
def test_markdown_links_to_repo_files_resolve(doc: Path) -> None:
    broken: list[str] = []
    for target in LINK.findall(doc.read_text(encoding="utf-8")):
        if re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith("#"):
            continue
        if not (doc.parent / target.split("#", 1)[0]).exists():
            broken.append(target)
    assert not broken, f"{doc.name}: broken links {broken}"
