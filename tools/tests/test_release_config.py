"""release-config-check against tmp repo trees built from the real files."""

import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest
from hac_tools.cli import app
from hac_tools.release_config import ReleaseConfigRequest, check_release_config
from typer.testing import CliRunner

REPO = Path(__file__).resolve().parents[2]
WORKFLOWS = ".github/workflows"
FILES = (
    ".release-please-manifest.json",
    "release-please-config.json",
    "plugin/plugin.yaml",
    f"{WORKFLOWS}/ci.yml",
    f"{WORKFLOWS}/release.yml",
    f"{WORKFLOWS}/release-please.yml",
)
OLD_PIN = '  - "hermes-access-admin>=0.1.0,<0.2.0"'
NEW_PIN = '  - "hermes-access-admin==0.1.1" # x-release-please-version'
SETUP_UV = "astral-sh/setup-uv@1db35dd8eee11c5894872e0b383ae6c406cf738d"


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    """A copy of the real wiring files, with the plugin admin pin in its final (pinned) form."""
    for rel in FILES:
        dest = tmp_path / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, dest)
    plugin = tmp_path / "plugin/plugin.yaml"
    plugin.write_text(plugin.read_text().replace(OLD_PIN, NEW_PIN))
    return tmp_path


def problems(root: Path) -> list[str]:
    return check_release_config(ReleaseConfigRequest(root=root))


def edit(root: Path, rel: str, old: str, new: str) -> None:
    path = root / rel
    text = path.read_text()
    assert old in text, old
    path.write_text(text.replace(old, new, 1))


def edit_json(root: Path, rel: str, change: Callable[[dict[str, object]], None]) -> None:
    path = root / rel
    data = cast("dict[str, object]", json.loads(path.read_text()))
    change(data)
    path.write_text(json.dumps(data))


def test_real_repo_files_pass() -> None:
    assert problems(REPO) == []


def test_pinned_copy_passes(tree: Path) -> None:
    assert problems(tree) == []


def test_manifest_plugin_version_drift(tree: Path) -> None:
    edit(tree, ".release-please-manifest.json", "0.1.1", "0.2.0")
    assert any("version 0.1.1 != manifest version 0.2.0" in p for p in problems(tree))


def test_admin_pin_drift(tree: Path) -> None:
    edit(tree, "plugin/plugin.yaml", "hermes-access-admin==0.1.1", "hermes-access-admin>=0.1.0,<0.2.0")
    assert any("must be pinned to hermes-access-admin==0.1.1" in p for p in problems(tree))


def test_admin_pin_annotation_missing(tree: Path) -> None:
    edit(tree, "plugin/plugin.yaml", '0.1.1" # x-release-please-version', '0.1.1"')
    assert any("lacks # x-release-please-version" in p for p in problems(tree))


def test_second_package_in_config(tree: Path) -> None:
    def add(data: dict[str, object]) -> None:
        cast("dict[str, object]", data["packages"])["packages/x"] = {}

    edit_json(tree, "release-please-config.json", add)
    assert any("packages must be exactly" in p for p in problems(tree))


def test_component_in_tag(tree: Path) -> None:
    edit(
        tree,
        "release-please-config.json",
        '"include-component-in-tag": false',
        '"include-component-in-tag": true',
    )
    assert any("include-component-in-tag must be false" in p for p in problems(tree))


def test_plugin_extra_file_missing(tree: Path) -> None:
    edit(
        tree,
        "release-please-config.json",
        '"extra-files": [{"type": "generic", "path": "plugin/plugin.yaml"}]',
        '"extra-files": []',
    )
    assert any("extra-files" in p for p in problems(tree))


def test_missing_dispatch(tree: Path) -> None:
    edit(tree, f"{WORKFLOWS}/release-please.yml", "gh workflow run release.yml", "echo release.yml")
    assert any("does not run `gh workflow run release.yml`" in p for p in problems(tree))


def test_missing_actions_write(tree: Path) -> None:
    edit(tree, f"{WORKFLOWS}/release-please.yml", "      actions: write", "      contents: read")
    assert any("actions: write" in p for p in problems(tree))


def test_publish_job_wrong_environment(tree: Path) -> None:
    edit(tree, f"{WORKFLOWS}/release.yml", "environment: pypi-admin", "environment: pypi")
    assert any("publish-admin environment is pypi, want pypi-admin" in p for p in problems(tree))


def test_publish_job_missing_environment(tree: Path) -> None:
    edit(tree, f"{WORKFLOWS}/release.yml", "    environment: pypi-cli\n", "")
    assert any("publish-cli environment is None" in p for p in problems(tree))


def test_publish_job_extra_permission(tree: Path) -> None:
    path = tree / WORKFLOWS / "release.yml"
    head, marker, tail = path.read_text().partition("  publish-cli:")
    path.write_text(
        head
        + marker
        + tail.replace("      id-token: write", "      id-token: write\n      contents: write", 1)
    )
    assert any("publish-cli permissions must be exactly id-token: write" in p for p in problems(tree))


def test_unpinned_uses(tree: Path) -> None:
    edit(tree, f"{WORKFLOWS}/ci.yml", SETUP_UV, "astral-sh/setup-uv@v10")
    assert any("astral-sh/setup-uv@v10` is not pinned" in p for p in problems(tree))


def test_release_yml_renamed(tree: Path) -> None:
    (tree / WORKFLOWS / "release.yml").rename(tree / WORKFLOWS / "publish.yml")
    assert any("release.yml: missing" in p for p in problems(tree))


def test_malformed_files_give_one_line(tree: Path) -> None:
    config = tree / "release-please-config.json"
    config.write_text("{nope")
    assert problems(tree) == ["release-config: release-please-config.json: not valid JSON"]
    config.unlink()
    assert problems(tree) == ["release-config: release-please-config.json: cannot read the file"]


def test_malformed_workflow_yaml(tree: Path) -> None:
    (tree / WORKFLOWS / "ci.yml").write_text("a: [unclosed")
    assert problems(tree) == [f"release-config: {WORKFLOWS}/ci.yml: not valid YAML"]


def test_cli_ok_and_failure(tree: Path) -> None:
    runner = CliRunner()
    ok = runner.invoke(app, ["release-config-check", "--root", str(tree)])
    assert ok.exit_code == 0
    assert "release-config-check: ok" in ok.output
    edit(tree, ".release-please-manifest.json", "0.1.1", "0.2.0")
    assert runner.invoke(app, ["release-config-check", "--root", str(tree)]).exit_code == 1
