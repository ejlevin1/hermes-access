"""Portal settings parsed from an env mapping (pure: ``app.py`` is the only reader of ``os.environ``)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

DEFAULT_STATIC_DIR: Final = Path("/app/static")
DEFAULT_CACHE_DIR: Final = Path("/data")
DEFAULT_SYNC_INTERVAL_SECONDS: Final = 21600
DEFAULT_GRAPH_BASE_URL: Final = "https://graph.microsoft.com/v1.0"
DEFAULT_LOGIN_BASE_URL: Final = "https://login.microsoftonline.com"
DEFAULT_LOG_LEVEL: Final = "INFO"


def _text(env: Mapping[str, str], key: str) -> str | None:
    """The stripped value of ``key``; ``None`` when missing or blank."""
    value = env.get(key, "").strip()
    return value or None


def _interval(env: Mapping[str, str]) -> int:
    """``PORTAL_SYNC_INTERVAL_SECONDS``: a non-negative int (0 = off); anything else -> the default."""
    raw = _text(env, "PORTAL_SYNC_INTERVAL_SECONDS")
    if raw is None or not raw.isdigit():
        return DEFAULT_SYNC_INTERVAL_SECONDS
    return int(raw)


@dataclass(frozen=True, slots=True)
class Settings:
    """Every portal setting; secrets are excluded from ``repr`` and nothing here ever raises on bad input."""

    gateway_url: str | None = None
    portal_token: str | None = field(default=None, repr=False)
    cf_team_domain: str | None = None
    cf_logout_url: str | None = None
    cf_portal_aud: str | None = None
    cf_admin_aud: str | None = None
    entra_tenant_id: str | None = None
    entra_client_id: str | None = None
    entra_client_secret: str | None = field(default=None, repr=False)
    static_dir: Path = DEFAULT_STATIC_DIR
    cache_dir: Path = DEFAULT_CACHE_DIR
    sync_interval_seconds: int = DEFAULT_SYNC_INTERVAL_SECONDS
    graph_base_url: str = DEFAULT_GRAPH_BASE_URL
    login_base_url: str = DEFAULT_LOGIN_BASE_URL
    log_level: str = DEFAULT_LOG_LEVEL

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> Settings:
        """Settings from ``env``: blank values count as missing, optional keys fall back to their defaults."""
        return cls(
            gateway_url=_text(env, "HERMES_ACCESS_GATEWAY_URL"),
            portal_token=_text(env, "HERMES_ACCESS_PORTAL_TOKEN"),
            cf_team_domain=_text(env, "CF_ACCESS_TEAM_DOMAIN"),
            cf_logout_url=_text(env, "CF_ACCESS_LOGOUT_URL"),
            cf_portal_aud=_text(env, "CF_ACCESS_PORTAL_AUD"),
            cf_admin_aud=_text(env, "CF_ACCESS_ADMIN_AUD"),
            entra_tenant_id=_text(env, "ENTRA_TENANT_ID"),
            entra_client_id=_text(env, "ENTRA_CLIENT_ID"),
            entra_client_secret=_text(env, "ENTRA_CLIENT_SECRET"),
            static_dir=Path(_text(env, "PORTAL_STATIC_DIR") or DEFAULT_STATIC_DIR),
            cache_dir=Path(_text(env, "PORTAL_CACHE_DIR") or DEFAULT_CACHE_DIR),
            sync_interval_seconds=_interval(env),
            graph_base_url=_text(env, "PORTAL_GRAPH_BASE_URL") or DEFAULT_GRAPH_BASE_URL,
            login_base_url=_text(env, "PORTAL_LOGIN_BASE_URL") or DEFAULT_LOGIN_BASE_URL,
            log_level=(_text(env, "PORTAL_LOG_LEVEL") or DEFAULT_LOG_LEVEL).upper(),
        )

    @property
    def logout_override_ignored(self) -> bool:
        """``CF_ACCESS_LOGOUT_URL`` is set but not ``https://`` (ignored; the app warns at startup)."""
        return self.cf_logout_url is not None and not self.cf_logout_url.startswith("https://")

    @property
    def logout_url(self) -> str:
        """The Cloudflare Access sign-out link: a valid override, else the team domain's, else ``""``."""
        if self.cf_logout_url is not None and not self.logout_override_ignored:
            return self.cf_logout_url
        if self.cf_team_domain is None:
            return ""
        team = self.cf_team_domain.rstrip("/")
        base = team if team.startswith(("https://", "http://")) else f"https://{team}"
        return f"{base}/cdn-cgi/access/logout"

    @property
    def gateway_configured(self) -> bool:
        """Gateway URL and portal token are set (else 503 ``not_configured`` and health ``unconfigured``)."""
        return self.gateway_url is not None and self.portal_token is not None

    @property
    def graph_configured(self) -> bool:
        """All three Entra values are set (else Entra sync is disabled)."""
        return None not in (self.entra_tenant_id, self.entra_client_id, self.entra_client_secret)

    @property
    def jwt_configured(self) -> bool:
        """Team domain and both AUDs are set (else the BFF cannot verify a JWT locally)."""
        return None not in (self.cf_team_domain, self.cf_portal_aud, self.cf_admin_aud)

    @property
    def scheduler_enabled(self) -> bool:
        """Background Entra sync runs: Graph configured and a non-zero interval."""
        return self.graph_configured and self.sync_interval_seconds > 0
