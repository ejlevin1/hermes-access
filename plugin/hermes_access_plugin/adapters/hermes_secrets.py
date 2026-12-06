"""``HermesSecretReader``: reads named secrets from the Hermes secret scope, else the process environment."""

from __future__ import annotations

import importlib
import logging
import os
from collections.abc import Callable, Mapping

log = logging.getLogger(__name__)


class HermesSecretReader:
    """``SecretReader`` over the Hermes runtime's secrets (never logs values).

    Inside Hermes the request's secret scope answers (``agent.secret_scope.get_secret``; outside a scope under
    multiplexing it raises, which reads as "not set"). Outside Hermes the process environment answers.
    """

    def __init__(self, env: Mapping[str, str] | None = None) -> None:
        self._env = os.environ if env is None else env

    def get(self, name: str) -> str | None:
        """See ``SecretReader.get``."""
        getter = self._scope_getter()
        if getter is None:
            return self._env.get(name) or None
        try:
            value = getter(name)
        except Exception as exc:  # UnscopedSecretError and any scope failure: not configured, no detail
            log.warning("hermes-access: secret scope unavailable (%s)", type(exc).__name__)
            return None
        return value if isinstance(value, str) and value else None

    @staticmethod
    def _scope_getter() -> Callable[[str], object] | None:
        try:
            module = importlib.import_module("agent.secret_scope")
        except ImportError:
            return None
        getter: Callable[[str], object] | None = getattr(module, "get_secret", None)
        return getter
