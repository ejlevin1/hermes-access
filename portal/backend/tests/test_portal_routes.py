from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from hermes_access_portal import app as app_module

if TYPE_CHECKING:
    import httpx

# "BFF routes" of the build plan, verbatim.
BFF_ROUTES = {
    ("GET", "/api/me"),
    ("GET", "/api/me/apps"),
    ("GET", "/admin/api/users"),
    ("GET", "/admin/api/users/{email}"),
    ("GET", "/admin/api/roles"),
    ("GET", "/admin/api/groups"),
    ("GET", "/admin/api/policies"),
    ("GET", "/admin/api/apps"),
    ("GET", "/admin/api/links"),
    ("GET", "/admin/api/default-roles"),
    ("GET", "/admin/api/audit"),
    ("POST", "/admin/api/check"),
    ("POST", "/admin/api/changes:preview"),
    ("POST", "/admin/api/changes"),
    ("POST", "/admin/api/sync/entra"),
    ("GET", "/admin/api/sync/status"),
    ("GET", "/healthz"),
}
CATCH_ALLS = ["/api/{rest:path}", "/admin/api/{rest:path}", "/assets/{asset_path:path}", "/{page_path:path}"]


def _routes(app: FastAPI) -> list[APIRoute]:
    return [route for route in app.routes if isinstance(route, APIRoute)]


def test_portal_every_bff_route_is_registered(app: FastAPI) -> None:
    declared = {(method, route.path) for route in _routes(app) for method in route.methods or ()}

    assert declared >= BFF_ROUTES


def test_portal_catch_alls_come_after_every_declared_route(app: FastAPI) -> None:
    paths = [route.path for route in _routes(app)]

    assert paths[-len(CATCH_ALLS) :] == CATCH_ALLS
    assert {path for _, path in BFF_ROUTES} <= set(paths[: -len(CATCH_ALLS)])


def test_portal_app_serves_no_openapi_docs(app: FastAPI) -> None:
    assert (app.openapi_url, app.docs_url, app.redoc_url) == (None, None, None)


@pytest.mark.anyio
@pytest.mark.parametrize("path", ["/api/nope", "/admin/api/nope", "/api/me/apps/extra"])
async def test_portal_unknown_api_routes_are_not_found(client: httpx.AsyncClient, path: str) -> None:
    for method in ("GET", "POST", "DELETE"):
        response = await client.request(method, path)
        assert response.status_code == 404
        assert response.json() == {"error": {"code": "not_found", "message": "no such route"}}


def test_portal_build_from_env_wires_without_network(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("HERMES_ACCESS_GATEWAY_URL", "HERMES_ACCESS_PORTAL_TOKEN", "ENTRA_CLIENT_SECRET"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("PORTAL_LOG_LEVEL", "WARNING")

    built = app_module.build_from_env()

    paths = {route.path for route in _routes(built)}
    assert {path for _, path in BFF_ROUTES} <= paths
