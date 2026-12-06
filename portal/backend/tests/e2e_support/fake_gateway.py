"""Fake plugin gateway + Cloudflare certs + Entra (login + Graph) for the browser suite.

Two uvicorn servers in one process (synthetic data, no network):

* the gateway (``--gateway-port``): ``/access/v1/...`` with a real bearer + JWT check; it can be switched off
  (the listener closes: connection refused) and on again through the control API;
* the "idp" (``--idp-port``): ``/cdn-cgi/access/certs`` (the JWKS), ``/login/<tenant>/oauth2/v2.0/token``,
  ``/graph/...`` (groups for alice), ``/ready`` and ``/__control/*`` (token minting, gateway switch, reset).

Run: ``python fake_gateway.py --gateway-port N --idp-port M``. (No ``from __future__ import annotations``:
FastAPI resolves the ``Annotated`` dependency aliases when the routes are defined.)
"""

import argparse
import asyncio
import contextlib
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, Final

import uvicorn
from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.responses import JSONResponse
from hermes_access_client.domain.ids import user_id

HERE: Final = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

from jwt_signer import ADMIN_AUD, PORTAL_AUD, JwtSigner, TokenSpec, verify_with_jwks  # noqa: E402
from store import APP_OWNER, Store, StoreError  # noqa: E402

PORTAL_TOKEN: Final = "p" * 32
TENANT: Final = "00000000-0000-0000-0000-000000000000"
AUDS: Final = {"portal": PORTAL_AUD, "admin": ADMIN_AUD}
GRAPH_GROUPS: Final = {
    "alice@example.com": [
        {"id": "00000000-0000-0000-0000-0000000000a1", "displayName": "Family"},
        {"id": "00000000-0000-0000-0000-0000000000a2", "displayName": "Admins"},
    ]
}


class ApiError(Exception):
    """Carries an ``ErrorBody`` answer."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


class World:
    """Everything the two apps share."""

    def __init__(self, team_domain: str) -> None:
        self.team_domain = team_domain
        self.signer = JwtSigner()
        self.store = Store()
        self.requests: list[str] = []
        self.gateway_up = True
        self.gateway_state = False  # what the supervisor has actually done (listener open / closed)
        self.switch = asyncio.Event()


def identity(world: World, authorization: str | None, jwt: str | None) -> tuple[str, str]:
    """(email, aud kind) after the bearer and JWT checks, else ``ApiError``."""
    if authorization != f"Bearer {PORTAL_TOKEN}":
        raise ApiError(401, "token_invalid", "portal token missing or wrong")
    claims = verify_with_jwks(jwt, world.signer.jwks()) if jwt and jwt.count(".") == 2 else None
    if claims is None or claims.get("iss") != world.team_domain:
        raise ApiError(401, "jwt_invalid", "the sign-in token is not valid")
    exp = claims.get("exp")
    if not isinstance(exp, int) or exp < datetime.now(UTC).timestamp():
        raise ApiError(401, "jwt_invalid", "the sign-in token expired")
    auds = claims.get("aud")
    kinds = [k for k, v in AUDS.items() if isinstance(auds, list) and v in auds]
    if not kinds:
        raise ApiError(401, "jwt_invalid", "the sign-in token is for another application")
    return user_id(str(claims.get("email", ""))), "admin" if "admin" in kinds else "portal"


def who(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
    x_hermes_user_jwt: Annotated[str | None, Header()] = None,
) -> tuple[str, str]:
    """(email, aud kind) of the caller; the world lives on ``app.state``."""
    return identity(request.app.state.world, authorization, x_hermes_user_jwt)


def admin(me: Annotated[tuple[str, str], Depends(who)]) -> str:
    """The caller's email, only when the token carries the admin AUD."""
    if me[1] != "admin":
        raise ApiError(403, "admin_required", "this needs the admin application")
    return me[0]


WhoDep = Annotated[tuple[str, str], Depends(who)]
AdminDep = Annotated[str, Depends(admin)]


def gateway_app(world: World) -> FastAPI:  # noqa: C901 - one flat route table
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.state.world = world
    store = world.store

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        return error(exc.status, exc.code, exc.message)

    @app.get("/access/v1/health")
    async def health() -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        return {"status": "ok", "api": "v1", "version": "0.0.0+e2e", "configured": True}

    @app.get("/access/v1/me")
    async def me(who_: WhoDep) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        email = who_[0]
        created = store.provision(email)
        body = store.user_body(email)
        if body["state"] == "disabled":
            raise ApiError(403, "user_disabled", "your access is disabled")
        return {
            k: body[k] for k in ("email", "name", "state", "roles", "groups", "first_seen", "last_seen")
        } | {"provisioned": created}

    @app.get("/access/v1/me/apps")
    async def my_apps(who_: WhoDep) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        email = who_[0]
        if email not in store.data["users"] or store.data["users"][email]["state"] == "disabled":
            raise ApiError(403, "user_disabled", "your access is disabled")
        return {"apps": store.my_apps(email)}

    @app.post("/access/v1/me/entra-groups")
    async def my_groups(who_: WhoDep, body: dict[str, Any]) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        del who_
        return {"groups": [g["name"] for g in body.get("groups", [])], "generation": store.generation}

    @app.get("/access/v1/admin/users")
    async def users(_: AdminDep) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        return {"users": [store.user_body(e) for e in sorted(store.data["users"])]}

    @app.get("/access/v1/admin/users/{email}")
    async def one_user(email: str, _: AdminDep) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        if user_id(email) not in store.data["users"]:
            raise ApiError(404, "not_found", f"unknown user {email}")
        return store.user_body(user_id(email))

    @app.get("/access/v1/admin/roles")
    async def roles(_: AdminDep) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        return {"roles": [{"id": i, **r} for i, r in sorted(store.data["roles"].items())]}

    @app.get("/access/v1/admin/groups")
    async def groups(_: AdminDep) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        return {"groups": [{"id": i, **g} for i, g in sorted(store.data["groups"].items())]}

    @app.get("/access/v1/admin/policies")
    async def policies(_: AdminDep) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        rows = [
            {"id": i, "text": p["text"], "owner": p["owner"], "enabled": p["enabled"]}
            for i, p in sorted(store.data["policies"].items())
        ]
        return {"policies": rows}

    @app.get("/access/v1/admin/apps")
    async def apps(_: AdminDep) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        return {"apps": store.data["apps"]}

    @app.get("/access/v1/admin/links")
    async def links(_: AdminDep) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        return {"links": [{"id": i, **link} for i, link in sorted(store.data["links"].items())]}

    @app.get("/access/v1/admin/default-roles")
    async def default_roles(_: AdminDep) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        return {"roles": store.data["default_roles"], "generation": store.generation}

    @app.get("/access/v1/admin/audit")
    async def audit(  # pyright: ignore[reportUnusedFunction]
        _: AdminDep, who_filter: Annotated[str | None, Query(alias="who")] = None, limit: int = 100
    ) -> dict[str, Any]:
        rows = [e for e in reversed(store.data["audit"]) if who_filter in (None, e["actor_name"])]
        return {"entries": rows[:limit]}

    @app.post("/access/v1/admin/check")
    async def check(_: AdminDep, body: dict[str, Any]) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        email = user_id(str(body["email"]))
        res = body["resource"]
        allow = (email, body["action"], res["type"], res["id"]) in store.decisions()
        ids = ["household-main"] if allow else []
        return {"allow": allow, "policy_ids": ids, "generation": store.generation, "errors": []}

    @app.post("/access/v1/admin/changes:preview")
    async def preview(_: AdminDep, body: dict[str, Any]) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        impact, issues, owned = store.apply(body["ops"], dry_run=True)
        return {
            "valid": not issues and not owned,
            "impact": impact,
            "validation": issues,
            "ownership": owned,
            "tests": [],
            "generation": store.generation,
        }

    @app.post("/access/v1/admin/changes", response_model=None)
    async def changes(who_: AdminDep, body: dict[str, Any]) -> Any:  # pyright: ignore[reportUnusedFunction]
        if body["expected_generation"] != store.generation:
            raise ApiError(409, "generation_moved", "the data changed since the preview; preview again")
        impact, issues, owned = store.apply(body["ops"], dry_run=False)
        if owned:
            raise ApiError(409, "owned", owned[0]["message"])
        if issues:
            return error(422, "validation", issues[0]["message"])
        store.bump()
        store.data["audit"].append(
            {
                "at": datetime.now(UTC).isoformat(timespec="seconds"),
                "actor_kind": "web",
                "actor_name": who_,
                "via": "portal",
                "reason": body["reason"],
                "ops": [o["op"] for o in body["ops"]],
                "generation": store.generation,
                "outcome": "applied",
            }
        )
        return {
            "applied": True,
            "generation": store.generation,
            "published": True,
            "impact": impact,
            "tests": [],
        }

    @app.post("/access/v1/admin/sync/entra")
    async def sync(_: AdminDep, body: dict[str, Any]) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        return {"users": len(body.get("users", [])), "generation": store.generation}

    @app.exception_handler(StoreError)
    async def _store_error(_: Request, exc: StoreError) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        return error(exc.status, exc.code, exc.message)

    return app


def idp_app(world: World) -> FastAPI:  # noqa: C901 - one flat route table
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/ready")
    async def ready() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        return {"status": "ok"}

    @app.get("/cdn-cgi/access/certs")
    async def certs() -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        return {**world.signer.jwks(), "public_cert": {}, "public_certs": []}

    @app.post("/login/{tenant}/oauth2/v2.0/token")
    async def token(tenant: str) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        del tenant
        return {"access_token": "graph-token-synthetic", "expires_in": 3600, "token_type": "Bearer"}

    @app.get("/graph/users/{email}/transitiveMemberOf/microsoft.graph.group")
    async def member_of(email: str) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        rows = GRAPH_GROUPS.get(user_id(email))
        if rows is None:
            return JSONResponse({"error": {"code": "Request_ResourceNotFound"}}, status_code=404)
        return JSONResponse({"value": rows})

    @app.get("/graph/users")
    async def lookup() -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        return {"value": []}

    @app.get("/__control/token")
    async def mint(email: str, aud: str = "portal", ttl: int = 3600) -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        exp = datetime.now(UTC) + timedelta(seconds=ttl)
        spec = TokenSpec(email=email, aud=AUDS[aud], exp=exp, issuer=world.team_domain)
        return {"token": world.signer.token(spec)}

    @app.post("/__control/gateway")
    async def gateway_switch(up: bool) -> dict[str, bool]:  # pyright: ignore[reportUnusedFunction]
        world.gateway_up = up
        world.switch.set()
        for _ in range(100):  # answer once the listener really is open / closed
            if world.gateway_state == up:
                break
            await asyncio.sleep(0.05)
        return {"up": world.gateway_state}

    @app.post("/__control/reset")
    async def reset() -> dict[str, int]:  # pyright: ignore[reportUnusedFunction]
        world.store.reset()
        return {"generation": world.store.generation}

    @app.post("/__control/move")
    async def move() -> dict[str, int]:  # pyright: ignore[reportUnusedFunction]
        """Another writer changed the store: bump the generation (``generation_moved`` on the next apply)."""
        world.store.bump()
        return {"generation": world.store.generation}

    @app.post("/__control/own")
    async def own() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        """Nothing to do: documents that ``example-app`` rows are owned by ``app:example-app``."""
        return {"owner": APP_OWNER}

    return app


def _server(app: FastAPI, port: int) -> uvicorn.Server:
    return uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", access_log=False)
    )


async def serve(gateway_port: int, idp_port: int) -> None:
    world = World(team_domain=f"http://127.0.0.1:{idp_port}")
    idp = _server(idp_app(world), idp_port)
    idp_task = asyncio.create_task(idp.serve())
    gateway: uvicorn.Server | None = None
    gateway_task: asyncio.Task[None] | None = None
    while not idp_task.done():
        if world.gateway_up and gateway is None:
            gateway = _server(gateway_app(world), gateway_port)
            gateway_task = asyncio.create_task(gateway.serve())
            while not gateway.started and not gateway_task.done():
                await asyncio.sleep(0.02)
            world.gateway_state = True
        elif not world.gateway_up and gateway is not None and gateway_task is not None:
            gateway.should_exit = True
            await gateway_task
            gateway, gateway_task = None, None
            world.gateway_state = False
        world.switch.clear()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(world.switch.wait(), timeout=0.5)
    if gateway is not None and gateway_task is not None:
        gateway.should_exit = True
        await gateway_task


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway-port", type=int, required=True)
    parser.add_argument("--idp-port", type=int, required=True)
    args = parser.parse_args()
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(serve(args.gateway_port, args.idp_port))


if __name__ == "__main__":
    main()
