"""Static site: index with CSP nonce, assets, missing static dir, unknown API."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import httpx
import pytest

if TYPE_CHECKING:
    from hermes_access_portal.domain.settings import Settings

HTML = '<html><script nonce="__CSP_NONCE__" src="/assets/app.js"></script></html>'


def _install(settings: Settings) -> None:
    root = settings.static_dir
    (root / "assets").mkdir()
    (root / "index.html").write_text(HTML)
    (root / "assets" / "app.js").write_text("console.log(1)")
    (root.parent / "secret.txt").write_text("outside")


@pytest.mark.anyio
@pytest.mark.parametrize("path", ["/", "/admin", "/admin/users", "/some/deep/page"])
async def test_static_other_gets_serve_index_with_nonce_and_csp(
    client: httpx.AsyncClient, settings: Settings, path: str
) -> None:
    _install(settings)

    response = await client.get(path)

    nonce = re.search(r'nonce="([^"]+)"', response.text)
    assert response.status_code == 200
    assert nonce is not None
    policy = response.headers["content-security-policy"]
    assert f"script-src 'self' 'nonce-{nonce.group(1)}'" in policy
    assert f"style-src 'self' 'nonce-{nonce.group(1)}'" in policy
    for part in (
        "default-src 'self'",
        "img-src 'self' data: https:",
        "connect-src 'self'",
        "frame-ancestors 'none'",
        "base-uri 'none'",
        "object-src 'none'",
    ):
        assert part in policy
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "same-origin"
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.anyio
async def test_static_nonce_is_fresh_per_response(client: httpx.AsyncClient, settings: Settings) -> None:
    _install(settings)

    first = (await client.get("/")).headers["content-security-policy"]
    second = (await client.get("/")).headers["content-security-policy"]

    assert first != second


@pytest.mark.anyio
async def test_static_assets_are_served_and_cannot_escape(
    client: httpx.AsyncClient, settings: Settings
) -> None:
    _install(settings)

    good = await client.get("/assets/app.js")
    missing = await client.get("/assets/none.js")
    escape = await client.get("/assets/%2e%2e/index.html")
    escape2 = await client.get("/assets/..%2f..%2fsecret.txt")

    assert (good.status_code, good.text) == (200, "console.log(1)")
    assert "javascript" in good.headers["content-type"]
    assert (missing.status_code, escape.status_code, escape2.status_code) == (404, 404, 404)


@pytest.mark.anyio
async def test_static_missing_dir_is_plain_503_but_api_still_works(
    client: httpx.AsyncClient, settings: Settings
) -> None:
    settings.static_dir.rmdir()

    page = await client.get("/")
    health = await client.get("/healthz")

    assert page.status_code == 503
    assert page.headers["content-type"].startswith("text/plain")
    assert health.status_code == 200
