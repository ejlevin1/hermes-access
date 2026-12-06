"""The plugin dir must resolve outside this repo's uv workspace (Hermes builds it standalone)."""

import tomllib
from pathlib import Path

import yaml

PLUGIN_DIR = Path(__file__).resolve().parents[1]


def test_plugin_pyproject_has_no_uv_sources() -> None:
    data = tomllib.loads((PLUGIN_DIR / "pyproject.toml").read_text(encoding="utf-8"))
    assert "sources" not in data.get("tool", {}).get("uv", {})


def test_plugin_internal_requirements_match_plugin_yaml() -> None:
    data = tomllib.loads((PLUGIN_DIR / "pyproject.toml").read_text(encoding="utf-8"))
    manifest = yaml.safe_load((PLUGIN_DIR / "plugin.yaml").read_text(encoding="utf-8"))
    pyproject_internal = [d for d in data["project"]["dependencies"] if d.startswith("hermes-access-")]
    yaml_internal = [d for d in manifest["python_dependencies"] if d.startswith("hermes-access-")]
    assert [d.split("==")[0] for d in pyproject_internal] == ["hermes-access-admin", "hermes-access-client"]
    assert pyproject_internal == yaml_internal
