"""Composition root of the client: the ONLY place that reads the environment (``from_config``)."""

from __future__ import annotations

import logging
import os
import pwd
from pathlib import Path

from hermes_access_client.adapters.cedar_engine import CedarEngine
from hermes_access_client.adapters.file_source import FileSnapshotSource
from hermes_access_client.adapters.system_clock import SystemClock
from hermes_access_client.adapters.yaml_config import YamlConfigSource
from hermes_access_client.domain.resolve import ConfigLookup, choose_config
from hermes_access_client.domain.settings import AccessSettings, FileLocation
from hermes_access_client.ports import Clock, PolicyEngine, SnapshotSource
from hermes_access_client.services.access_client import AccessClient

log = logging.getLogger(__name__)

ENV_CONFIG = "HERMES_ACCESS_CONFIG"
ENV_REAL_HOME = "HERMES_REAL_HOME"


def lookup_from_env(path: Path | None = None) -> ConfigLookup:
    """Capture the config search inputs from the process: ``path``, the two env vars and the pwd home."""
    return ConfigLookup(
        explicit=path,
        env_config=os.environ.get(ENV_CONFIG) or None,
        real_home=os.environ.get(ENV_REAL_HOME) or None,
        pwd_home=Path(pwd.getpwuid(os.getuid()).pw_dir),
    )


def load_settings(lookup: ConfigLookup) -> AccessSettings:
    """Find and load the config for ``lookup`` (raises ``ConfigError``). Shared by client, admin, CLI,
    plugin."""
    path = choose_config(lookup, Path.is_file)
    return YamlConfigSource(home=lookup.home).load(path)


def default_engine() -> PolicyEngine:
    """The policy engine every package decides through."""
    return CedarEngine()


def build_source(settings: AccessSettings, clock: Clock) -> SnapshotSource:
    """The snapshot source configured in ``snapshot.source``."""
    source = settings.snapshot.source
    if isinstance(source, FileLocation):
        return FileSnapshotSource(source.path, clock=clock)
    raise NotImplementedError("snapshot source kind 'redis' is reserved (no lane builds it in 0.1)")


def build_client(settings: AccessSettings, *, app: str) -> AccessClient:
    """Wire an ``AccessClient`` for ``app`` from loaded settings."""
    clock = SystemClock()
    return AccessClient(app=app, source=build_source(settings, clock), engine=default_engine(), clock=clock)


def from_config(path: Path | None = None, *, app: str) -> AccessClient:
    """Build the client for ``app``. Config search: ``path`` > ``$HERMES_ACCESS_CONFIG`` >
    ``$HERMES_REAL_HOME/.hermes/hermes-access-control.yaml`` > ``<pwd
    home>/.hermes/hermes-access-control.yaml``.
    """
    settings = load_settings(lookup_from_env(path))
    log.debug("building access client for app %s", app)
    return build_client(settings, app=app)
