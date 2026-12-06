"""``load_api_settings_file``: missing is None, invalid is ``ConfigError``."""

from __future__ import annotations

from pathlib import Path

import pytest
from hermes_access_client.domain.errors import ConfigError
from hermes_access_plugin.adapters.api_settings_file import load_api_settings_file


def test_missing_file_is_none(tmp_path: Path) -> None:
    assert load_api_settings_file(tmp_path / "hermes-access-api.yaml") is None


def test_valid_file_parses(tmp_path: Path) -> None:
    path = tmp_path / "hermes-access-api.yaml"
    path.write_text("v: 1\nenabled: false\n", encoding="utf-8")
    settings = load_api_settings_file(path)
    assert settings is not None
    assert not settings.enabled


@pytest.mark.parametrize("text", ["v: [", "v: 1\nenabled: true\n", "v: 1\nbogus: 1\n"])
def test_invalid_file_raises_config_error(tmp_path: Path, text: str) -> None:
    path = tmp_path / "hermes-access-api.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError):
        load_api_settings_file(path)
