"""Real dependencies: the client's config search, the admin composition root, the Hermes session id and the
``/access/v1`` API's production adapters."""

from __future__ import annotations

import importlib
import logging
import os
from collections.abc import Callable
from pathlib import Path

from hermes_access_admin.app import build_admin
from hermes_access_client.adapters.system_clock import SystemClock
from hermes_access_client.app import build_source, load_settings, lookup_from_env
from hermes_access_client.domain.api_settings import ApiSettings, api_settings_path
from hermes_access_client.domain.errors import ConfigError
from hermes_access_client.domain.resolve import choose_config
from hermes_access_client.domain.settings import AccessSettings

from . import __version__
from .adapters.api_settings_file import load_api_settings_file
from .adapters.cf_access_verifier import CfAccessVerifier
from .adapters.hermes_secrets import HermesSecretReader
from .adapters.https_key_fetcher import HttpsKeyFetcher
from .api.deps import ApiDeps
from .ports import TokenVerifier
from .runtime import Deps

log = logging.getLogger(__name__)


def _settings() -> AccessSettings:
    return load_settings(lookup_from_env())


def _session_id() -> str:
    try:
        module = importlib.import_module("gateway.session_context")  # only exists inside Hermes
    except ImportError:
        return ""
    getter: Callable[[str, str], str] = module.get_session_env
    return getter("HERMES_SESSION_ID", "")


def _published_generation(settings: AccessSettings) -> int | None:
    loaded = build_source(settings, SystemClock()).current()
    return None if loaded is None else loaded.snapshot.generation


def _load_api_settings() -> ApiSettings | None:
    """``$HERMES_ACCESS_API_CONFIG``, else ``hermes-access-api.yaml`` next to the access config; None when
    the file is missing."""
    access_config = choose_config(lookup_from_env(), Path.is_file)
    return load_api_settings_file(api_settings_path(os.environ, access_config))


def _api_deps() -> ApiDeps:
    keys = HttpsKeyFetcher()
    clock = SystemClock()

    def build_verifier(settings: ApiSettings) -> TokenVerifier:
        if settings.cf_access is None:
            raise ConfigError("API settings have no cf_access")
        return CfAccessVerifier(settings.cf_access, keys=keys, clock=clock)

    return ApiDeps(
        load_api_settings=_load_api_settings,
        build_verifier=build_verifier,
        secrets=HermesSecretReader(),
        keys=keys,
        clock=clock,
        version=__version__,
    )


def real_deps() -> Deps:
    """Dependencies reading the real environment (called once by ``register``)."""
    return Deps(
        load_settings=_settings,
        build_admin=build_admin,
        session_id=_session_id,
        published_generation=_published_generation,
        api=_api_deps(),
    )
