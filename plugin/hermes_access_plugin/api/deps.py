"""``ApiDeps``: what the API needs from the outside world (wired in ``wiring.py``; fakes in tests)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from hermes_access_client.domain.api_settings import ApiSettings

from ..ports import Clock, KeyFetcher, SecretReader, TokenVerifier  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only


@dataclass(frozen=True, slots=True, kw_only=True)
class ApiDeps:
    """Factories and ports of the API. ``load_api_settings`` returns None when the file is missing."""

    load_api_settings: Callable[[], ApiSettings | None]
    build_verifier: Callable[[ApiSettings], TokenVerifier]
    secrets: SecretReader
    keys: KeyFetcher
    clock: Clock
    version: str = "0.0.0"
