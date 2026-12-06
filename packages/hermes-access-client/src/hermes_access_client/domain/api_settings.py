"""``ApiSettings`` v1: the ``/access/v1`` API's own config file (``hermes-access-api.yaml``).

Kept apart from ``AccessSettings`` so the access config schema (read by older clients) never changes. The
file is ``$HERMES_ACCESS_API_CONFIG`` or, when unset, ``hermes-access-api.yaml`` next to the resolved access
config; a missing or disabled file means no routes.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from hermes_access_client.domain.errors import ConfigError
from hermes_access_client.domain.versioned import parse_versioned

API_SETTINGS_VERSION: Final = 1
API_SETTINGS_FILE: Final = "hermes-access-api.yaml"
API_CONFIG_ENV: Final = "HERMES_ACCESS_API_CONFIG"
DEFAULT_TOKEN_ENV: Final = "HERMES_ACCESS_PORTAL_TOKEN"

_STRICT = ConfigDict(frozen=True, extra="forbid")


class CfAccessSettings(BaseModel):
    """Cloudflare Access: the team domain (JWT ``iss``, JWKS host) and the AUD tags of both applications."""

    model_config = _STRICT

    team_domain: str = Field(pattern=r"^https://[A-Za-z0-9.-]+$")
    portal_aud: str = Field(min_length=1)
    admin_aud: str = Field(min_length=1)
    jwks_ttl_seconds: int = Field(default=3600, ge=60, le=86400)


class ApiLimits(BaseModel):
    """Request body cap and the in-memory rate limits."""

    model_config = _STRICT

    max_body_bytes: int = Field(default=65536, ge=1024, le=1048576)
    per_user_per_minute: int = Field(default=60, ge=1)
    failed_auth_per_minute: int = Field(default=20, ge=1)


class ApiSettings(BaseModel):
    """API settings v1 (``extra="forbid"``). ``token_env`` names the secret holding the portal token."""

    model_config = _STRICT

    v: Literal[1] = 1
    enabled: bool = False
    token_env: str = Field(default=DEFAULT_TOKEN_ENV, pattern=r"^[A-Z_][A-Z0-9_]*$")
    cf_access: CfAccessSettings | None = None
    limits: ApiLimits = Field(default_factory=ApiLimits)

    @model_validator(mode="after")
    def _enabled_needs_cf_access(self) -> Self:
        if self.enabled and self.cf_access is None:
            raise ValueError("cf_access is required when the API is enabled")
        return self


def parse_api_settings(raw: object) -> ApiSettings:
    """Validate decoded YAML as ApiSettings v1; a newer ``v`` or invalid fields raise ``ConfigError``."""
    return parse_versioned(
        raw, ApiSettings, supported=API_SETTINGS_VERSION, error=ConfigError, what="API settings"
    )


def api_settings_path(env: Mapping[str, str], access_config: Path) -> Path:
    """Where the API settings live: ``env[API_CONFIG_ENV]`` when set, else next to ``access_config``."""
    explicit = env.get(API_CONFIG_ENV, "").strip()
    if explicit:
        return Path(explicit).expanduser()
    return access_config.parent / API_SETTINGS_FILE
