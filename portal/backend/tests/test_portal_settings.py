from __future__ import annotations

from pathlib import Path

from hermes_access_portal.app import Settings, settings_from_env
from hermes_access_portal.domain.settings import (
    DEFAULT_GRAPH_BASE_URL,
    DEFAULT_LOGIN_BASE_URL,
    DEFAULT_SYNC_INTERVAL_SECONDS,
)

ZERO = "00000000-0000-0000-0000-000000000000"
TOKEN = "portal-token-value-xyz"
SECRET = "entra-secret-value-xyz"

FULL_ENV = {
    "HERMES_ACCESS_GATEWAY_URL": "http://gateway.example.com:8642",
    "HERMES_ACCESS_PORTAL_TOKEN": TOKEN,
    "CF_ACCESS_TEAM_DOMAIN": "https://team.example.com",
    "CF_ACCESS_PORTAL_AUD": "a" * 64,
    "CF_ACCESS_ADMIN_AUD": "b" * 64,
    "ENTRA_TENANT_ID": ZERO,
    "ENTRA_CLIENT_ID": ZERO,
    "ENTRA_CLIENT_SECRET": SECRET,
}


def test_portal_settings_defaults_when_env_is_empty() -> None:
    settings = settings_from_env({})

    assert settings == Settings()
    assert settings.static_dir == Path("/app/static")
    assert settings.cache_dir == Path("/data")
    assert settings.sync_interval_seconds == DEFAULT_SYNC_INTERVAL_SECONDS == 21600
    assert settings.graph_base_url == DEFAULT_GRAPH_BASE_URL
    assert settings.login_base_url == DEFAULT_LOGIN_BASE_URL
    assert settings.log_level == "INFO"
    assert not settings.gateway_configured
    assert not settings.graph_configured
    assert not settings.jwt_configured
    assert not settings.scheduler_enabled


def test_portal_settings_reads_every_key() -> None:
    env = FULL_ENV | {
        "PORTAL_STATIC_DIR": "/srv/static",
        "PORTAL_CACHE_DIR": "/srv/cache",
        "PORTAL_SYNC_INTERVAL_SECONDS": "60",
        "PORTAL_GRAPH_BASE_URL": "http://graph.example.com",
        "PORTAL_LOGIN_BASE_URL": "http://login.example.com",
        "PORTAL_LOG_LEVEL": "debug",
    }

    settings = settings_from_env(env)

    assert settings.gateway_url == "http://gateway.example.com:8642"
    assert settings.portal_token == TOKEN
    assert settings.cf_team_domain == "https://team.example.com"
    assert (settings.cf_portal_aud, settings.cf_admin_aud) == ("a" * 64, "b" * 64)
    assert (settings.entra_tenant_id, settings.entra_client_id) == (ZERO, ZERO)
    assert settings.entra_client_secret == SECRET
    assert settings.static_dir == Path("/srv/static")
    assert settings.cache_dir == Path("/srv/cache")
    assert settings.sync_interval_seconds == 60
    assert settings.graph_base_url == "http://graph.example.com"
    assert settings.login_base_url == "http://login.example.com"
    assert settings.log_level == "DEBUG"
    assert settings.gateway_configured
    assert settings.graph_configured
    assert settings.jwt_configured
    assert settings.scheduler_enabled


def test_portal_settings_blank_values_count_as_missing() -> None:
    settings = settings_from_env(dict.fromkeys(FULL_ENV, "  "))

    assert settings == Settings()


def test_portal_settings_missing_token_leaves_gateway_unconfigured() -> None:
    env = {k: v for k, v in FULL_ENV.items() if k != "HERMES_ACCESS_PORTAL_TOKEN"}

    assert not settings_from_env(env).gateway_configured


def test_portal_settings_missing_entra_value_disables_sync() -> None:
    env = {k: v for k, v in FULL_ENV.items() if k != "ENTRA_CLIENT_SECRET"}

    settings = settings_from_env(env)

    assert not settings.graph_configured
    assert not settings.scheduler_enabled


def test_portal_settings_interval_zero_turns_the_scheduler_off() -> None:
    settings = settings_from_env(FULL_ENV | {"PORTAL_SYNC_INTERVAL_SECONDS": "0"})

    assert settings.graph_configured
    assert settings.sync_interval_seconds == 0
    assert not settings.scheduler_enabled


def test_portal_settings_bad_interval_falls_back_to_default() -> None:
    for raw in ("soon", "-5", "1.5"):
        settings = settings_from_env({"PORTAL_SYNC_INTERVAL_SECONDS": raw})
        assert settings.sync_interval_seconds == DEFAULT_SYNC_INTERVAL_SECONDS


def test_portal_settings_repr_hides_secrets() -> None:
    text = repr(settings_from_env(FULL_ENV))

    assert TOKEN not in text
    assert SECRET not in text
    assert "gateway.example.com" in text


def test_portal_settings_logout_url_defaults_from_the_team_domain() -> None:
    assert settings_from_env(FULL_ENV).logout_url == "https://team.example.com/cdn-cgi/access/logout"
    bare = settings_from_env({"CF_ACCESS_TEAM_DOMAIN": "team.example.com/"})
    assert bare.logout_url == "https://team.example.com/cdn-cgi/access/logout"


def test_portal_settings_logout_override_needs_https() -> None:
    good = settings_from_env(FULL_ENV | {"CF_ACCESS_LOGOUT_URL": "https://sso.example.com/bye"})
    bad = settings_from_env(FULL_ENV | {"CF_ACCESS_LOGOUT_URL": "http://sso.example.com/bye"})

    assert good.logout_url == "https://sso.example.com/bye"
    assert not good.logout_override_ignored
    assert bad.logout_override_ignored
    assert bad.logout_url == "https://team.example.com/cdn-cgi/access/logout"


def test_portal_settings_logout_url_is_empty_when_unconfigured() -> None:
    assert settings_from_env({}).logout_url == ""
    assert settings_from_env({"CF_ACCESS_LOGOUT_URL": "ftp://x"}).logout_url == ""
