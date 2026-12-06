"""The runtime seam: what the commands need from the outside world (tests build one with fakes)."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from hermes_access_admin.services.api import AdminApi
from hermes_access_client.domain.settings import AccessSettings


@dataclass(frozen=True, slots=True)
class LoadedConfig:
    """A config file found and parsed, paths resolved."""

    path: Path
    settings: AccessSettings


@dataclass(frozen=True, slots=True, kw_only=True)
class Runtime:
    """What the commands need from the outside world; tests build one with fakes."""

    admin: Callable[[Path | None], AdminApi]
    load_config: Callable[[Path | None], LoadedConfig]
    config_target: Callable[[Path | None], Path]
    now: Callable[[], datetime]
    user: Callable[[], str]
    api_config_path: Callable[[Path | None], Path] | None = None
