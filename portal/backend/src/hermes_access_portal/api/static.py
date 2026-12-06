"""The built React UI: ``/assets/*``, ``index.html`` (with CSP) for other GETs; unknown API -> 404."""

from __future__ import annotations

import logging
import mimetypes
import secrets
from pathlib import Path
from typing import Final

from fastapi import APIRouter, Response

from hermes_access_portal.api.http import error_response, secured

logger = logging.getLogger(__name__)

NONCE_PLACEHOLDER: Final = "__CSP_NONCE__"
API_METHODS: Final = ["GET", "POST", "PUT", "PATCH", "DELETE"]
UNAVAILABLE_PAGE: Final = "The portal UI is not installed. The API is still available.\n"


def content_security_policy(nonce: str) -> str:
    """The CSP sent with ``index.html`` (script and style only with this response's nonce)."""
    return (
        f"default-src 'self'; script-src 'self' 'nonce-{nonce}'; style-src 'self' 'nonce-{nonce}'; "
        "img-src 'self' data: https:; connect-src 'self'; frame-ancestors 'none'; "
        "base-uri 'none'; object-src 'none'"
    )


class StaticSite:
    """Serves files from ``static_dir`` (``PORTAL_STATIC_DIR``) without escaping it."""

    def __init__(self, static_dir: Path) -> None:
        self._static_dir = static_dir

    def asset(self, asset_path: str) -> Response:
        """``/assets/<asset_path>``: the built file or 404."""
        root = (self._static_dir / "assets").resolve()
        target = (root / asset_path).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            return error_response(404, "not_found", "no such asset")
        media_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        headers = {
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "public, max-age=31536000, immutable",
        }
        return Response(content=target.read_bytes(), media_type=media_type, headers=headers)

    def index(self) -> Response:
        """``index.html`` with a fresh nonce and ``content_security_policy``."""
        try:
            html = (self._static_dir / "index.html").read_text(encoding="utf-8")
        except OSError:
            logger.warning("index.html is missing under the static dir")
            return secured(Response(UNAVAILABLE_PAGE, status_code=503, media_type="text/plain"))
        nonce = secrets.token_urlsafe(16)
        response = Response(html.replace(NONCE_PLACEHOLDER, nonce), media_type="text/html")
        response.headers["Content-Security-Policy"] = content_security_policy(nonce)
        return secured(response)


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
