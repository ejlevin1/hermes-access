"""Composition root of the CLI: wires the real runtime (config search, admin service, clock, OS user)."""

from __future__ import annotations

import os
import pwd
from datetime import UTC, datetime
from pathlib import Path

from hermes_access_admin.app import build_admin
from hermes_access_admin.services.api import AdminApi
from hermes_access_client.app import load_settings, lookup_from_env
from hermes_access_client.domain.api_settings import api_settings_path
from hermes_access_client.domain.resolve import choose_config, config_candidates

from hermes_access_cli.domain.runtime import LoadedConfig, Runtime


def load_config(path: Path | None) -> LoadedConfig:
    """Find (explicit > env > real home > pwd home) and load the config."""
    lookup = lookup_from_env(path)
    found = choose_config(lookup, Path.is_file)
    return LoadedConfig(path=found, settings=load_settings(lookup))


def build_service(path: Path | None) -> AdminApi:
    """The admin service for the config found from ``path``."""
    return build_admin(load_config(path).settings)


def config_target(path: Path | None) -> Path:
    """Where ``config init`` writes: ``path`` or the first default location."""
    return config_candidates(lookup_from_env(path))[0]


def api_config_path(path: Path | None) -> Path:
    """Where ``hermes-access-api.yaml`` is: ``$HERMES_ACCESS_API_CONFIG`` or next to the access config."""
    return api_settings_path(os.environ, load_config(path).path)


def os_user() -> str:
    """The OS user name from the password database."""
    return pwd.getpwuid(os.getuid()).pw_name


def utc_now() -> datetime:
    """Current time, timezone-aware."""
    return datetime.now(UTC)


def default_runtime() -> Runtime:
    """The runtime the installed command uses."""
    return Runtime(
        admin=build_service,
        load_config=load_config,
        config_target=config_target,
        now=utc_now,
        user=os_user,
        api_config_path=api_config_path,
    )
