"""hermes-access portal BFF: forwards the caller's Cloudflare Access JWT to the plugin's ``/access/v1``."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version


def portal_version() -> str:
    """The installed distribution version (``0.0.0+unknown`` outside an install)."""
    try:
        return version("hermes-access-portal")
    except PackageNotFoundError:
        return "0.0.0+unknown"


__all__ = ["portal_version"]
