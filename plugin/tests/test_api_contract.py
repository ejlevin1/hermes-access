"""Contract of the /access/v1 plugin layer: ports' fakes, ApiError, stubs and the registration order."""

import logging

import pytest
from hermes_access_client.domain.api_settings import ApiSettings, CfAccessSettings
from hermes_access_plugin.adapters.cf_access_verifier import CfAccessVerifier
from hermes_access_plugin.adapters.hermes_secrets import HermesSecretReader
from hermes_access_plugin.api import app as api_app
from hermes_access_plugin.api.errors import ApiError
from hermes_access_plugin.api.identity import authenticate, check_portal_token
from hermes_access_plugin.api.routes import API_PREFIX, ROUTES
from hermes_access_plugin.api.service import AccessApiService
from hermes_access_plugin.ports import VerifiedIdentity
from hermes_access_plugin.registration import register_tools
from hermes_access_plugin.testing import (
    FakeAdmin,
    FakeClock,
    FakeCtx,
    FakeKeyFetcher,
    FakeSecrets,
    FakeVerifier,
    World,
    fake_api_deps,
)

ALICE = VerifiedIdentity(email="alice@example.com", aud_kind="portal", exp=1_800_000_600.0)
ADMIN = VerifiedIdentity(email="bob@example.com", aud_kind="admin", exp=1_800_000_600.0)
CF = CfAccessSettings(team_domain="https://team.example.com", portal_aud="a" * 64, admin_aud="b" * 64)


def test_fake_verifier_maps_tokens_and_enforces_the_admin_aud() -> None:
    verifier = FakeVerifier(identities={"jwt-a": ALICE, "jwt-b": ADMIN})
    assert verifier.verify("jwt-a", admin=False) == ALICE
    assert verifier.verify("jwt-b", admin=True) == ADMIN
    with pytest.raises(ApiError) as denied:
        verifier.verify("jwt-a", admin=True)
    assert (denied.value.status, denied.value.code) == (403, "admin_required")
    with pytest.raises(ApiError) as unknown:
        verifier.verify("forged", admin=False)
    assert (unknown.value.status, unknown.value.code) == (401, "jwt_invalid")
    assert verifier.calls == [("jwt-a", False), ("jwt-b", True), ("jwt-a", True), ("forged", False)]


def test_fake_verifier_raises_its_configured_error_first() -> None:
    verifier = FakeVerifier(identities={"jwt-a": ALICE}, error=ApiError(503, "auth_unavailable", "no keys"))
    with pytest.raises(ApiError, match="auth_unavailable"):
        verifier.verify("jwt-a", admin=False)


def test_fake_secrets_keys_and_clock() -> None:
    assert FakeSecrets({"HERMES_ACCESS_PORTAL_TOKEN": "t"}).get("HERMES_ACCESS_PORTAL_TOKEN") == "t"
    assert FakeSecrets().get("HERMES_ACCESS_PORTAL_TOKEN") is None
    keys = FakeKeyFetcher({"https://example.com/certs": b"{}"})
    assert keys.fetch("https://example.com/certs") == b"{}"
    with pytest.raises(OSError, match="unreachable"):
        keys.fetch("https://example.com/other")
    assert keys.calls == ["https://example.com/certs", "https://example.com/other"]
    clock = FakeClock(t=10.0)
    clock.advance(5)
    assert clock.now() == 15.0


def test_api_error_renders_the_error_body() -> None:
    body = ApiError(409, "generation_moved", "re-read and retry").body()
    assert body.model_dump() == {"error": {"code": "generation_moved", "message": "re-read and retry"}}


def test_routes_cover_the_contract() -> None:
    assert API_PREFIX == "/access/v1"
    assert len(ROUTES) == 17
    assert ("POST", "admin/changes:preview") in ROUTES
    assert ("GET", "health") in ROUTES


def test_api_stubs_raise_not_implemented() -> None:
    service = AccessApiService(FakeAdmin())  # type: ignore[arg-type]
    settings = ApiSettings(enabled=True, cf_access=CF)
    stubs = (
        lambda: service.me(ALICE),
        service.users,
        lambda: check_portal_token("Bearer x", settings=settings, secrets=FakeSecrets()),
        lambda: authenticate("jwt", admin=False, verifier=FakeVerifier()),
        lambda: CfAccessVerifier(CF, keys=FakeKeyFetcher(), clock=FakeClock()).verify("jwt", admin=False),
        lambda: HermesSecretReader().get("HERMES_ACCESS_PORTAL_TOKEN"),
        lambda: api_app.register_api(FakeCtx("assistant"), World(settings=Exception()).deps()),
    )
    for stub in stubs:
        with pytest.raises(NotImplementedError):
            stub()


def test_api_registers_before_the_tools_and_a_failure_keeps_the_tools(
    world: World, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    order: list[str] = []

    def failing_register_api(ctx: object, deps: object) -> None:
        order.append("api")
        raise RuntimeError("boom")

    monkeypatch.setattr("hermes_access_plugin.registration.register_api", failing_register_api)
    world.api = fake_api_deps()
    ctx = FakeCtx("assistant")
    with caplog.at_level(logging.WARNING):
        register_tools(ctx, world.deps())
    assert order == ["api"]
    assert len(ctx.tools) == 22
    warnings = [r for r in caplog.records if r.levelname == "WARNING"]
    assert len(warnings) == 1
    assert "/access/v1" in warnings[0].getMessage()


def test_api_registers_for_profiles_outside_tools_profiles(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str] = []

    def recording_register_api(ctx: FakeCtx, deps: object) -> None:
        seen.append(ctx.profile_name)

    monkeypatch.setattr("hermes_access_plugin.registration.register_api", recording_register_api)
    world.api = fake_api_deps()
    ctx = FakeCtx("household")
    register_tools(ctx, world.deps())
    assert seen == ["household"]
    assert ctx.tools == {}


def test_without_api_deps_register_api_is_not_called(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected_register_api(ctx: object, deps: object) -> None:
        pytest.fail("register_api called without api deps")

    monkeypatch.setattr("hermes_access_plugin.registration.register_api", unexpected_register_api)
    register_tools(FakeCtx("assistant"), world.deps())
