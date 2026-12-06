"""The real aiohttp routes over FakeVerifier/FakeSecrets and a stub AdminApi (no pytest plugin)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from hermes_access_admin.domain.errors import GenerationMovedError, OwnershipError
from hermes_access_client.domain.api_settings import ApiLimits, ApiSettings, CfAccessSettings
from hermes_access_plugin.api.deps import ApiDeps
from hermes_access_plugin.api.errors import ApiError
from hermes_access_plugin.api.routes import ROUTES, ApiHandlers
from hermes_access_plugin.api.service import AccessApiService
from hermes_access_plugin.ports import VerifiedIdentity
from hermes_access_plugin.testing import FakeClock, FakeKeyFetcher, FakeSecrets, FakeVerifier

if TYPE_CHECKING:
    from hermes_access_plugin.api.fakes import StubAdmin

TOKEN = "portal-token-value"
BEARER = {"Authorization": f"Bearer {TOKEN}"}
ALICE = VerifiedIdentity(email="alice@example.com", aud_kind="portal", exp=1.0)
BOB = VerifiedIdentity(email="bob@example.com", aud_kind="admin", exp=1.0)
CF = CfAccessSettings(team_domain="https://team.example.com", portal_aud="a" * 64, admin_aud="b" * 64)
ALICE_H = {**BEARER, "X-Hermes-User-JWT": "jwt-alice"}
BOB_H = {**BEARER, "X-Hermes-User-JWT": "jwt-bob"}
OP = {"op": "set_policy_enabled", "id": "p1", "enabled": False}


def run(
    admin: StubAdmin,
    scenario: Callable[[TestClient[Any, Any]], Awaitable[None]],
    *,
    limits: ApiLimits | None = None,
    verifier: FakeVerifier | None = None,
    secrets: FakeSecrets | None = None,
) -> None:
    settings = ApiSettings(enabled=True, cf_access=CF, limits=limits or ApiLimits())
    chosen = verifier or FakeVerifier(identities={"jwt-alice": ALICE, "jwt-bob": BOB})
    deps = ApiDeps(
        load_api_settings=lambda: settings,
        build_verifier=lambda _s: chosen,
        secrets=secrets or FakeSecrets({"HERMES_ACCESS_PORTAL_TOKEN": TOKEN}),
        keys=FakeKeyFetcher(),
        clock=FakeClock(),
        version="9.9.9",
    )

    async def main() -> None:
        app = web.Application()
        ApiHandlers(deps, settings, lambda: AccessApiService(admin)).add_to(app)  # type: ignore[arg-type]
        async with TestClient(TestServer(app)) as client:
            await scenario(client)

    asyncio.run(main())


def error_code(body: dict[str, Any]) -> str:
    return body["error"]["code"]


def test_health_is_open_and_leaks_nothing(stub_admin: StubAdmin) -> None:
    async def scenario(client: TestClient[Any, Any]) -> None:
        response = await client.get("/access/v1/health")
        assert response.status == 200
        body = await response.json()
        assert body == {"status": "ok", "api": "v1", "version": "9.9.9", "configured": True}
        assert TOKEN not in json.dumps(body)

    run(stub_admin, scenario)
    assert stub_admin.calls == []


def test_health_reports_unconfigured(stub_admin: StubAdmin) -> None:
    async def scenario(client: TestClient[Any, Any]) -> None:
        assert (await (await client.get("/access/v1/health")).json())["configured"] is False
        response = await client.get("/access/v1/me", headers=ALICE_H)
        assert (response.status, error_code(await response.json())) == (503, "not_configured")

    run(stub_admin, scenario, secrets=FakeSecrets())


def test_every_route_but_health_rejects_a_missing_token(stub_admin: StubAdmin) -> None:
    async def scenario(client: TestClient[Any, Any]) -> None:
        for method, path in ROUTES:
            if path == "health":
                continue
            response = await client.request(
                method, f"/access/v1/{path.replace('{email}', 'alice@example.com')}"
            )
            assert response.status == 401, path
            assert error_code(await response.json()) == "token_invalid"
        wrong = await client.get("/access/v1/me", headers={"Authorization": "Bearer nope"})
        assert wrong.status == 401

    run(stub_admin, scenario, limits=ApiLimits(failed_auth_per_minute=1000))
    assert stub_admin.calls == []


def test_token_without_jwt_is_401(stub_admin: StubAdmin) -> None:
    async def scenario(client: TestClient[Any, Any]) -> None:
        response = await client.get("/access/v1/me", headers=BEARER)
        assert (response.status, error_code(await response.json())) == (401, "jwt_invalid")
        forged = await client.get("/access/v1/me", headers={**BEARER, "X-Hermes-User-JWT": "forged"})
        assert forged.status == 401

    run(stub_admin, scenario)


def test_portal_aud_on_an_admin_route_is_403(stub_admin: StubAdmin) -> None:
    async def scenario(client: TestClient[Any, Any]) -> None:
        response = await client.get("/access/v1/admin/users", headers=ALICE_H)
        assert (response.status, error_code(await response.json())) == (403, "admin_required")
        ok = await client.get("/access/v1/admin/users", headers=BOB_H)
        assert ok.status == 200
        assert (await ok.json())["users"][0]["email"] == "alice@example.com"

    run(stub_admin, scenario)


def test_auth_unavailable_is_503(stub_admin: StubAdmin) -> None:
    async def scenario(client: TestClient[Any, Any]) -> None:
        response = await client.get("/access/v1/me", headers=ALICE_H)
        assert (response.status, error_code(await response.json())) == (503, "auth_unavailable")

    run(stub_admin, scenario, verifier=FakeVerifier(error=ApiError(503, "auth_unavailable", "keys")))


def test_me_provisions_and_a_disabled_user_is_403(stub_admin: StubAdmin) -> None:
    async def scenario(client: TestClient[Any, Any]) -> None:
        response = await client.get("/access/v1/me", headers=ALICE_H)
        body = await response.json()
        assert (response.status, body["email"], body["provisioned"]) == (200, "alice@example.com", True)
        assert "Access-Control-Allow-Origin" not in response.headers

    run(stub_admin, scenario)
    stub_admin.state = "disabled"

    async def disabled(client: TestClient[Any, Any]) -> None:
        response = await client.get("/access/v1/me", headers=ALICE_H)
        assert (response.status, error_code(await response.json())) == (403, "user_disabled")

    run(stub_admin, disabled)


def test_admin_reads_and_links(stub_admin: StubAdmin) -> None:
    async def scenario(client: TestClient[Any, Any]) -> None:
        for path in (
            "roles",
            "groups",
            "policies",
            "apps",
            "links",
            "default-roles",
            "audit",
            "users/alice@example.com",
        ):
            response = await client.get(f"/access/v1/admin/{path}", headers=BOB_H)
            assert response.status == 200, path
        missing = await client.get("/access/v1/admin/users/ghost@example.com", headers=BOB_H)
        assert (missing.status, error_code(await missing.json())) == (404, "not_found")
        apps = await client.get("/access/v1/me/apps", headers=ALICE_H)
        assert (await apps.json())["apps"][0]["id"] == "docs"
        bad = await client.get("/access/v1/admin/audit?limit=0", headers=BOB_H)
        assert bad.status == 422

    run(stub_admin, scenario)


def test_changes_errors_map_to_409_and_422(stub_admin: StubAdmin) -> None:
    payload = {"ops": [OP], "reason": "why", "expected_generation": 7}

    async def scenario(client: TestClient[Any, Any]) -> None:
        ok = await client.post("/access/v1/admin/changes", json=payload, headers=BOB_H)
        assert ok.status == 200
        assert (await ok.json())["generation"] == 9
        stub_admin.raises["apply"] = GenerationMovedError(7, 8)
        moved = await client.post("/access/v1/admin/changes", json=payload, headers=BOB_H)
        assert (moved.status, error_code(await moved.json())) == (409, "generation_moved")
        stub_admin.raises["apply"] = OwnershipError("Hermes::Role::x", "app:example-app", "remove_entity")
        owned = await client.post("/access/v1/admin/changes", json=payload, headers=BOB_H)
        assert (owned.status, error_code(await owned.json())) == (409, "owned")
        bad_bodies: list[dict[str, Any]] = [
            {**payload, "reason": ""},
            {**payload, "reason": "  "},
            {"ops": [], "reason": "x", "expected_generation": 1},
            {**payload, "extra": 1},
        ]
        for bad in bad_bodies:
            response = await client.post("/access/v1/admin/changes", json=bad, headers=BOB_H)
            assert (response.status, error_code(await response.json())) == (422, "validation")
        raw = await client.post("/access/v1/admin/changes", data=b"{nope", headers=BOB_H)
        assert raw.status == 422

    run(stub_admin, scenario)


def test_ops_outside_the_allow_list_are_422(stub_admin: StubAdmin) -> None:
    async def scenario(client: TestClient[Any, Any]) -> None:
        for op in ({"op": "add_policy", "id": "p", "text": "x", "owner": "admin"}, {"op": "mark_gone"}):
            body = {"ops": [op], "reason": "x", "expected_generation": 1}
            response = await client.post("/access/v1/admin/changes", json=body, headers=BOB_H)
            assert (response.status, error_code(await response.json())) == (422, "op_not_allowed")
            preview = await client.post("/access/v1/admin/changes:preview", json={"ops": [op]}, headers=BOB_H)
            assert error_code(await preview.json()) == "op_not_allowed"

    run(stub_admin, scenario)
    assert "apply" not in [name for name, _ in stub_admin.calls]


def test_body_cap_by_content_length_and_by_read(stub_admin: StubAdmin) -> None:
    async def scenario(client: TestClient[Any, Any]) -> None:
        big = b"x" * 2000
        declared = await client.post("/access/v1/admin/check", data=big, headers=BOB_H)
        assert (declared.status, error_code(await declared.json())) == (413, "body_too_large")

        async def stream() -> Any:
            yield b"y" * 1500
            yield b"y" * 1500

        chunked = await client.post("/access/v1/admin/check", data=stream(), headers=BOB_H)
        assert (chunked.status, error_code(await chunked.json())) == (413, "body_too_large")

    run(stub_admin, scenario, limits=ApiLimits(max_body_bytes=1024))


def test_per_user_rate_limit(stub_admin: StubAdmin) -> None:
    async def scenario(client: TestClient[Any, Any]) -> None:
        first = [await client.get("/access/v1/me/apps", headers=ALICE_H) for _ in range(2)]
        assert [r.status for r in first] == [200, 200]
        limited = await client.get("/access/v1/me/apps", headers=ALICE_H)
        assert (limited.status, error_code(await limited.json())) == (429, "rate_limited")
        other = await client.get("/access/v1/me/apps", headers=BOB_H)
        assert other.status == 200

    run(stub_admin, scenario, limits=ApiLimits(per_user_per_minute=2))


def test_failed_auth_rate_limit_is_per_caller(stub_admin: StubAdmin) -> None:
    async def scenario(client: TestClient[Any, Any]) -> None:
        for _ in range(2):
            assert (await client.get("/access/v1/me", headers={"Authorization": "Bearer x"})).status == 401
        blocked = await client.get("/access/v1/me", headers={"Authorization": "Bearer x"})
        assert (blocked.status, error_code(await blocked.json())) == (429, "rate_limited")
        # a valid caller is never locked out by someone else's failures
        assert (await client.get("/access/v1/me", headers=ALICE_H)).status == 200

    run(stub_admin, scenario, limits=ApiLimits(failed_auth_per_minute=2))


def test_jwt_failures_are_keyed_per_token_and_403_is_not_counted(stub_admin: StubAdmin) -> None:
    async def scenario(client: TestClient[Any, Any]) -> None:
        bad = {**ALICE_H, "X-Hermes-User-JWT": "garbage"}
        for _ in range(2):
            assert (await client.get("/access/v1/me", headers=bad)).status == 401
        again = await client.get("/access/v1/me", headers=bad)
        assert (again.status, error_code(await again.json())) == (429, "rate_limited")
        for _ in range(4):  # authenticated non-admin on admin pages: 403, never counted
            assert (await client.get("/access/v1/admin/users", headers=ALICE_H)).status == 403
        assert (await client.get("/access/v1/me", headers=ALICE_H)).status == 200

    run(stub_admin, scenario, limits=ApiLimits(failed_auth_per_minute=2))


def test_unexpected_errors_are_500_without_details(stub_admin: StubAdmin) -> None:
    stub_admin.raises["list_users"] = RuntimeError("secret detail /home/x")

    async def scenario(client: TestClient[Any, Any]) -> None:
        response = await client.get("/access/v1/admin/users", headers=BOB_H)
        text = await response.text()
        assert (response.status, "secret detail" in text) == (500, False)
        assert error_code(json.loads(text)) == "internal"

    run(stub_admin, scenario)


def test_entra_groups_and_sync_and_check_and_preview(stub_admin: StubAdmin) -> None:
    async def scenario(client: TestClient[Any, Any]) -> None:
        groups = {"display_name": "Alice", "groups": [{"id": "g1", "name": "Team"}]}
        mine = await client.post("/access/v1/me/entra-groups", json=groups, headers=ALICE_H)
        assert (mine.status, (await mine.json())["groups"]) == (200, ["g1"])
        sync = await client.post(
            "/access/v1/admin/sync/entra",
            json={"users": [{"email": "New@Example.com", "groups": []}]},
            headers=BOB_H,
        )
        assert (sync.status, (await sync.json())["users"]) == (200, 1)
        check = {
            "email": "alice@example.com",
            "action": "profile.view",
            "resource": {"type": "Hermes::Profile", "id": "assistant"},
        }
        checked = await client.post("/access/v1/admin/check", json=check, headers=BOB_H)
        assert (await checked.json())["allow"] is True
        preview = await client.post("/access/v1/admin/changes:preview", json={"ops": [OP]}, headers=BOB_H)
        assert (preview.status, (await preview.json())["generation"]) == (200, 7)

    run(stub_admin, scenario)
