"""Real dependencies: the client's config search, the admin composition root, the Hermes session id."""

from __future__ import annotations

import importlib
import logging
from collections.abc import Callable

from hermes_access_admin.app import build_admin
from hermes_access_client.adapters.system_clock import SystemClock
from hermes_access_client.app import build_source, load_settings, lookup_from_env
from hermes_access_client.domain.settings import AccessSettings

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


def real_deps() -> Deps:
    """Dependencies reading the real environment (called once by ``register``)."""
    return Deps(
        load_settings=_settings,
        build_admin=build_admin,
        session_id=_session_id,
        published_generation=_published_generation,
    )
