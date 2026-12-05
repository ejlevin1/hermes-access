from __future__ import annotations

from pathlib import Path

import pytest
from hermes_access_client import from_config
from hermes_access_client.adapters.yaml_config import YamlConfigSource
from hermes_access_client.app import ENV_CONFIG, ENV_REAL_HOME, build_client, load_settings, lookup_from_env
from hermes_access_client.domain.errors import ConfigError
from hermes_access_client.domain.resolve import ConfigLookup
from hermes_access_client.domain.settings import FileLocation, parse_settings

CONFIG = """\
v: 1
store: {path: store.sqlite}
snapshot:
  sinks: [{kind: file, path: snap/snapshot.json}]
  source: {kind: file, path: ~/snap.json}
"""


@pytest.fixture
def config_file(tmp_path: Path) -> Path:
    path = tmp_path / "cfg" / "hermes-access-control.yaml"
    path.parent.mkdir()
    path.write_text(CONFIG, encoding="utf-8")
    return path


@pytest.mark.adapter
def test_yaml_config_resolves_paths(config_file: Path, tmp_path: Path) -> None:
    settings = YamlConfigSource(home=tmp_path / "home").load(config_file)
    assert settings.store.path == config_file.parent / "store.sqlite"
    assert settings.snapshot.sinks[0] == FileLocation(path=config_file.parent / "snap/snapshot.json")
    assert settings.snapshot.source == FileLocation(path=tmp_path / "home/snap.json")


@pytest.mark.adapter
@pytest.mark.parametrize("text", ["v: [", "v: 1\nstore: {}\n", "- a\n"])
def test_yaml_config_errors_are_config_errors(tmp_path: Path, text: str) -> None:
    path = tmp_path / "c.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError):
        YamlConfigSource(home=tmp_path).load(path)


@pytest.mark.adapter
def test_yaml_config_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="cannot read"):
        YamlConfigSource(home=tmp_path).load(tmp_path / "missing.yaml")


@pytest.mark.adapter
def test_load_settings_searches_homes(config_file: Path, tmp_path: Path) -> None:
    home = tmp_path / "real"
    (home / ".hermes").mkdir(parents=True)
    (home / ".hermes/hermes-access-control.yaml").write_text(CONFIG, encoding="utf-8")
    settings = load_settings(ConfigLookup(real_home=str(home), pwd_home=tmp_path / "pwd"))
    assert settings.store.path == home / ".hermes/store.sqlite"
    with pytest.raises(ConfigError):
        load_settings(ConfigLookup(pwd_home=tmp_path / "pwd"))


def test_lookup_from_env_reads_only_the_named_vars(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv(ENV_CONFIG, str(tmp_path / "c.yaml"))
    monkeypatch.setenv(ENV_REAL_HOME, "")
    lookup = lookup_from_env()
    assert lookup.env_config == str(tmp_path / "c.yaml")
    assert lookup.real_home is None
    assert lookup.pwd_home.is_absolute()


def test_from_config_builds_a_client_over_the_file_source(config_file: Path) -> None:
    client = from_config(config_file, app="example-app")
    assert client.generation is None  # no snapshot published yet: deny everything
    assert client.health().source_kind == "file"


def test_redis_source_is_reserved() -> None:
    settings = parse_settings(
        {
            "store": {"path": "s"},
            "snapshot": {
                "sinks": [{"kind": "file", "path": "x"}],
                "source": {"kind": "redis", "url_env": "HAC_REDIS_URL"},
            },
        }
    )
    with pytest.raises(NotImplementedError, match="reserved"):
        build_client(settings, app="example-app")
