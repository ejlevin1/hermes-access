"""aiohttp handlers of ``/access/v1``: parse -> ``AccessApiService`` -> JSON.

Order per request: body cap (413) -> portal token -> JWT (admin AUD for ``admin/...``) -> rate limits (429)
-> parse (422) -> service -> JSON. No CORS headers: the portal's backend is the only caller.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from http import HTTPStatus
from typing import Final

from aiohttp import web
from hermes_access_admin.domain.errors import AccessAdminError
from hermes_access_client.domain.access_api import (
    ChangesPreviewRequest,
    ChangesRequest,
    CheckRequestBody,
    EntraGroupsRequest,
    EntraSyncRequest,
    ErrorBody,
    HealthResponse,
)
from hermes_access_client.domain.api_settings import ApiSettings
from hermes_access_client.domain.errors import HermesAccessError
from pydantic import BaseModel

from ..ports import VerifiedIdentity  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only
from .deps import ApiDeps
from .errors import ApiError
from .identity import authenticate, check_portal_token
from .limits import RateLimiter
from .parsing import parse_audit_query, parse_body
from .service import AccessApiService

log = logging.getLogger(__name__)

API_PREFIX: Final = "/access/v1"
JWT_HEADER: Final = "X-Hermes-User-JWT"


@dataclass(frozen=True, slots=True, kw_only=True)
class Call:
    """One authorised request handed to a route: the service, the caller, the raw body and the URL parts."""

    service: AccessApiService
    caller: VerifiedIdentity
    body: bytes
    query: dict[str, str]
    match: dict[str, str]


@dataclass(frozen=True, slots=True, kw_only=True)
class RouteSpec:
    """``(method, path)`` of a route, whether it needs the admin AUD and what it runs."""

    method: str
    path: str
    admin: bool
    run: Callable[[Call], BaseModel]


def _specs() -> tuple[RouteSpec, ...]:
    def route(method: str, path: str, run: Callable[[Call], BaseModel], *, admin: bool = False) -> RouteSpec:
        return RouteSpec(method=method, path=path, admin=admin or path.startswith("admin/"), run=run)

    return (
        route("GET", "me", lambda c: c.service.me(c.caller)),
        route("GET", "me/apps", lambda c: c.service.my_apps(c.caller)),
        route(
            "POST",
            "me/entra-groups",
            lambda c: c.service.my_entra_groups(c.caller, parse_body(c.body, EntraGroupsRequest)),
        ),
        route("GET", "admin/users", lambda c: c.service.users()),
        route("GET", "admin/users/{email}", lambda c: c.service.user(c.match["email"])),
        route("GET", "admin/roles", lambda c: c.service.roles()),
        route("GET", "admin/groups", lambda c: c.service.groups()),
        route("GET", "admin/policies", lambda c: c.service.policies()),
        route("GET", "admin/apps", lambda c: c.service.apps()),
        route("GET", "admin/links", lambda c: c.service.links()),
        route("GET", "admin/default-roles", lambda c: c.service.default_roles()),
        route("GET", "admin/audit", lambda c: c.service.audit(parse_audit_query(c.query))),
        route("POST", "admin/check", lambda c: c.service.check(parse_body(c.body, CheckRequestBody))),
        route(
            "POST",
            "admin/changes:preview",
            lambda c: c.service.preview(c.caller, parse_body(c.body, ChangesPreviewRequest)),
        ),
        route(
            "POST", "admin/changes", lambda c: c.service.apply(c.caller, parse_body(c.body, ChangesRequest))
        ),
        route(
            "POST",
            "admin/sync/entra",
            lambda c: c.service.sync_entra(c.caller, parse_body(c.body, EntraSyncRequest)),
        ),
    )


SPECS: Final = _specs()

ROUTES: Final[tuple[tuple[str, str], ...]] = (("GET", "health"), *((s.method, s.path) for s in SPECS))
"""``(method, path under API_PREFIX)`` of every route."""


def json_response(model: BaseModel, status: int = 200) -> web.Response:
    """A JSON response of ``model``."""
    return web.Response(
        text=model.model_dump_json(), status=status, content_type="application/json", charset="utf-8"
    )


def error_response(error: ApiError) -> web.Response:
    """The ``{"error": {...}}`` response of ``error``."""
    body: ErrorBody = error.body()
    return json_response(body, error.status)


class ApiHandlers:
    """The handlers of one registered API (settings, ports and limiters)."""

    def __init__(
        self, deps: ApiDeps, settings: ApiSettings, build_service: Callable[[], AccessApiService]
    ) -> None:
        self._deps = deps
        self._settings = settings
        self._verifier = deps.build_verifier(settings)
        self._build_service = build_service
        self._failed = RateLimiter(settings.limits.failed_auth_per_minute, deps.clock)
        self._users = RateLimiter(settings.limits.per_user_per_minute, deps.clock)

    def add_to(self, app: web.Application) -> None:
        """Register every route on ``app`` (the gateway's un-frozen router)."""
        app.router.add_get(f"{API_PREFIX}/health", self.health)
        for spec in SPECS:
            app.router.add_route(spec.method, f"{API_PREFIX}/{spec.path}", self._handler(spec))

    async def health(self, _request: web.Request) -> web.Response:
        """``GET health``: no auth, no secrets or counts."""
        configured = bool(self._deps.secrets.get(self._settings.token_env))
        return json_response(HealthResponse(version=self._deps.version, configured=configured))

    def _handler(self, spec: RouteSpec) -> Callable[[web.Request], Awaitable[web.Response]]:
        async def handle(request: web.Request) -> web.Response:
            try:
                return await self._serve(spec, request)
            except ApiError as exc:
                return error_response(exc)
            except (AccessAdminError, HermesAccessError, OSError) as exc:
                log.warning("hermes-access: API request failed (%s)", type(exc).__name__)
                return error_response(ApiError(500, "internal", "internal error"))
            except Exception as exc:  # last resort: no details to the caller
                log.warning("hermes-access: API request crashed (%s)", type(exc).__name__)
                return error_response(ApiError(500, "internal", "internal error"))

        return handle

    async def _serve(self, spec: RouteSpec, request: web.Request) -> web.Response:
        limits = self._settings.limits
        body = await self._read_body(request, limits.max_body_bytes)
        caller = await self._authenticate(spec, request)
        if not self._users.hit(caller.email):
            raise ApiError(429, "rate_limited", "too many requests")
        call = Call(
            service=self._build_service(),
            caller=caller,
            body=body,
            query=dict(request.query),
            match=dict(request.match_info),
        )
        return json_response(await asyncio.to_thread(spec.run, call))

    async def _authenticate(self, spec: RouteSpec, request: web.Request) -> VerifiedIdentity:
        remote = request.remote or "unknown"
        jwt = request.headers.get(JWT_HEADER)
        token_key = f"token:{remote}"
        try:
            check_portal_token(
                request.headers.get("Authorization"), settings=self._settings, secrets=self._deps.secrets
            )
        except ApiError as exc:
            self._count_failure(token_key, exc)
            raise
        jwt_key = "jwt:" + (hashlib.sha256(jwt.encode()).hexdigest()[:16] if jwt else remote)
        if self._failed.blocked(jwt_key):
            raise ApiError(429, "rate_limited", "too many failed authentications")
        try:
            return await asyncio.to_thread(self._verify, jwt, admin=spec.admin)
        except ApiError as exc:
            if exc.status == HTTPStatus.UNAUTHORIZED:
                self._failed.hit(jwt_key)
            raise

    def _count_failure(self, key: str, exc: ApiError) -> None:
        """A bad portal token: 429 once this client used its allowance, else count the 401."""
        if self._failed.blocked(key):
            raise ApiError(429, "rate_limited", "too many failed authentications") from exc
        if exc.status == HTTPStatus.UNAUTHORIZED:
            self._failed.hit(key)

    def _verify(self, jwt: str | None, *, admin: bool) -> VerifiedIdentity:
        return authenticate(jwt, admin=admin, verifier=self._verifier)

    @staticmethod
    async def _read_body(request: web.Request, limit: int) -> bytes:
        declared = request.content_length
        if declared is not None and declared > limit:
            raise ApiError(413, "body_too_large", "request body too large")
        data = await request.content.read(limit + 1)
        if len(data) > limit:
            raise ApiError(413, "body_too_large", "request body too large")
        return data
