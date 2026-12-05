"""``YamlConfigSource``: reads the access-control YAML file into ``AccessSettings`` with paths resolved."""

from __future__ import annotations

import logging
from pathlib import Path

import yaml

from hermes_access_client.domain.errors import ConfigError
from hermes_access_client.domain.settings import AccessSettings, parse_settings

log = logging.getLogger(__name__)


class YamlConfigSource:
    """``ConfigSource`` for YAML files. ``home`` is what ``~`` means (``HERMES_REAL_HOME`` or the pwd
    home)."""

    def __init__(self, *, home: Path) -> None:
        self._home = home

    def load(self, path: Path) -> AccessSettings:
        """Parse ``path``; relative paths resolve against its directory. Raises ``ConfigError``."""
        try:
            raw: object = yaml.safe_load(path.read_text(encoding="utf-8"))
        except OSError as exc:
            raise ConfigError(f"cannot read config {path}: {exc.strerror}") from exc
        except yaml.YAMLError as exc:
            raise ConfigError(f"config {path} is not valid YAML: {exc}") from exc
        settings = parse_settings(raw).resolved(base_dir=path.parent, home=self._home)
        log.debug("loaded settings from %s", path)
        return settings
