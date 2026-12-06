"""The built React UI: ``/assets/*``, ``index.html`` (with CSP) for other GETs; unknown API -> 404."""

from __future__ import annotations

from pathlib import Path
from typing import Final

from fastapi import APIRouter, Response

from hermes_access_portal.api.http import error_response

CONTENT_SECURITY_POLICY: Final = (
    "default-src 'self'; img-src 'self' data: https:; style-src 'self'; script-src 'self'; "
    "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
)
"""Sent with ``index.html``."""

API_METHODS: Final = ["GET", "POST", "PUT", "PATCH", "DELETE"]


class StaticSite:
    """Serves files from ``static_dir`` (``PORTAL_STATIC_DIR``) without escaping it."""

    def __init__(self, static_dir: Path) -> None:
        self._static_dir = static_dir

    def asset(self, asset_path: str) -> Response:
        """``/assets/<asset_path>``: the built file or 404."""
        raise NotImplementedError

    def index(self) -> Response:
        """``index.html`` with ``CONTENT_SECURITY_POLICY``."""
        raise NotImplementedError


async def _not_found() -> Response:
    return error_response(404, "not_found", "no such route")


def add_fallback_routes(router: APIRouter, site: StaticSite) -> None:
    """Add the catch-alls to ``router``; call LAST so every declared route wins."""
    router.add_api_route("/api/{rest:path}", _not_found, methods=API_METHODS)
    router.add_api_route("/admin/api/{rest:path}", _not_found, methods=API_METHODS)

    @router.get("/assets/{asset_path:path}")
    async def get_asset(asset_path: str) -> Response:  # pyright: ignore[reportUnusedFunction]
        return site.asset(asset_path)

    @router.get("/{page_path:path}")
    async def get_page() -> Response:  # pyright: ignore[reportUnusedFunction]
        return site.index()
