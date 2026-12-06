"""The shipped examples validate with the CLI, and every repo-file link in README/docs resolves."""

import json
import re
import shutil
from pathlib import Path

import pytest
from hermes_access_cli.cli.main import app
from hermes_access_client.domain.manifest_v2 import ManifestV2, parse_any_manifest
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[3]
LINK = re.compile(r"\]\(([^)\s]+)\)")
EXAMPLE_CONFIG = ROOT / "examples" / "hermes-access-control.example.yaml"
EXAMPLE_API_CONFIG = ROOT / "examples" / "hermes-access-api.example.yaml"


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


def test_example_manifest_v2_parses_with_roles_and_launcher() -> None:
    raw = json.loads((ROOT / "examples" / "manifests" / "example-app-v2.json").read_text(encoding="utf-8"))
    manifest = parse_any_manifest(raw)
    assert isinstance(manifest, ManifestV2)
    assert [r.id for r in manifest.roles] == ["example-app-staff"]
    assert manifest.launcher is not None
    assert manifest.launcher.roles == ("example-app-staff",)


@pytest.mark.xfail(
    strict=True,
    reason="needs: cli/validate.py parses v1 only; use parse_any_manifest (OPEN in the docs lane report)",
)
def test_example_manifest_v2_validates_offline_with_cli() -> None:
    manifest = ROOT / "examples" / "manifests" / "example-app-v2.json"
    result = CliRunner().invoke(app, ["validate", "manifest", str(manifest), "--offline"])
    assert result.exit_code == 0, result.output


def test_example_api_config_validates(tmp_path: Path) -> None:
    config = tmp_path / "hermes-access-api.yaml"
    shutil.copy(EXAMPLE_API_CONFIG, config)
    config.chmod(0o600)
    result = CliRunner().invoke(app, ["config", "validate-api", str(config)])
    assert result.exit_code == 0, result.output


def test_example_api_config_holds_no_token_value() -> None:
    text = EXAMPLE_API_CONFIG.read_text(encoding="utf-8")
    assert "token_env: HERMES_ACCESS_PORTAL_TOKEN" in text
    assert not re.search(r"^\s*token:", text, re.MULTILINE)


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
