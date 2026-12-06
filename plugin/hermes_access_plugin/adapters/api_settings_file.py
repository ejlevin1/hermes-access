"""``load_api_settings_file``: reads ``hermes-access-api.yaml`` (None when the file does not exist)."""

from __future__ import annotations

import logging
from pathlib import Path

import yaml
from hermes_access_client.domain.api_settings import ApiSettings, parse_api_settings
from hermes_access_client.domain.errors import ConfigError

log = logging.getLogger(__name__)


def load_api_settings_file(path: Path) -> ApiSettings | None:
    """``ApiSettings`` of ``path``; None when it does not exist. Unreadable or invalid: ``ConfigError``."""
    if not path.is_file():
        log.info("hermes-access: no API config at %s", path)
        return None
    try:
        raw: object = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigError(f"cannot read API config {path}: {exc.strerror}") from exc
    except yaml.YAMLError as exc:
        raise ConfigError(f"API config {path} is not valid YAML: {exc}") from exc
    return parse_api_settings(raw)
