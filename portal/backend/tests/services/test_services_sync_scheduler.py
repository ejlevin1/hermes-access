"""Sync service + scheduler on in-memory fakes and the fake clock."""

from __future__ import annotations

import json
from datetime import timedelta

import pytest
from fakes import FakeClock, FakeGateway, FakeGraph, FakeVerifier
from hermes_access_portal.domain.errors import PortalError
from hermes_access_portal.domain.records import GatewayReply, GraphGroup, GraphUser, VerifiedIdentity
from hermes_access_portal.domain.wire import PortalSyncRequest
from hermes_access_portal.services.scheduler import SyncScheduler
from hermes_access_portal.services.sync import SyncService

ALICE = "alice@example.com"
ADMIN_JWT = "admin-jwt-1"
INTERVAL = 600
USERS = json.dumps({"users": [{"email": ALICE, "state": "active"}]}).encode()


def _service(
    gateway: FakeGateway,
    graph: FakeGraph,
    verifier: FakeVerifier,
    clock: FakeClock,
    *,
    configured: bool = True,
) -> SyncService:
    return SyncService(
        gateway=gateway,
        graph=graph,
        verifier=verifier,
        clock=clock,
        interval_seconds=INTERVAL,
        graph_configured=configured,
    )


def _admin(clock: FakeClock, *, minutes: int = 60) -> VerifiedIdentity:
    return VerifiedIdentity(email=ALICE, aud="admin", exp=clock.current + timedelta(minutes=minutes))


def _prepare(gateway: FakeGateway, graph: FakeGraph) -> None:
    gateway.script("GET", "admin/users", GatewayReply(status=200, body=USERS))
    graph.add(GraphUser(email=ALICE, display_name=None, groups=(GraphGroup(id="g-1", name="G"),)))


@pytest.mark.anyio
async def test_scheduler_skips_without_an_admin_session(
    gateway: FakeGateway, graph: FakeGraph, verifier: FakeVerifier, clock: FakeClock
) -> None:
    sync = _service(gateway, graph, verifier, clock)

    await SyncScheduler(sync=sync, clock=clock, interval_seconds=INTERVAL).run_once()

    assert gateway.calls == []
    assert sync.status().admin_session is False
    assert sync.status().last_run_at is None


@pytest.mark.anyio
async def test_scheduler_uses_the_remembered_admin_jwt_while_valid(
    gateway: FakeGateway, graph: FakeGraph, verifier: FakeVerifier, clock: FakeClock
) -> None:
    _prepare(gateway, graph)
    verifier.allow(ADMIN_JWT, _admin(clock))
    sync = _service(gateway, graph, verifier, clock)
    await sync.remember_admin(ADMIN_JWT)

    await SyncScheduler(sync=sync, clock=clock, interval_seconds=INTERVAL).run_once()

    assert {c.jwt for c in gateway.calls} == {ADMIN_JWT}
    assert [c.path for c in gateway.calls] == ["admin/users", "admin/sync/entra"]
    status = sync.status()
    assert (status.admin_session, status.last_error) == (True, None)
    assert status.last_ok_at == clock.current


@pytest.mark.anyio
async def test_scheduler_drops_the_session_five_minutes_before_exp(
    gateway: FakeGateway, graph: FakeGraph, verifier: FakeVerifier, clock: FakeClock
) -> None:
    _prepare(gateway, graph)
    verifier.allow(ADMIN_JWT, _admin(clock, minutes=30))
    sync = _service(gateway, graph, verifier, clock)
    await sync.remember_admin(ADMIN_JWT)
    clock.advance(25 * 60 - 1)
    assert sync.status().admin_session is True

    clock.advance(1)
    await SyncScheduler(sync=sync, clock=clock, interval_seconds=INTERVAL).run_once()

    assert sync.status().admin_session is False
    assert gateway.calls == []


@pytest.mark.anyio
async def test_remember_admin_ignores_unverified_and_portal_tokens(
    gateway: FakeGateway, graph: FakeGraph, verifier: FakeVerifier, clock: FakeClock
) -> None:
    verifier.allow(
        "portal-jwt", VerifiedIdentity(email=ALICE, aud="portal", exp=clock.current + timedelta(hours=1))
    )
    sync = _service(gateway, graph, verifier, clock)

    await sync.remember_admin("forged")
    await sync.remember_admin("portal-jwt")

    assert sync.status().admin_session is False


@pytest.mark.anyio
async def test_scheduled_run_failure_is_recorded_not_raised(
    gateway: FakeGateway, graph: FakeGraph, verifier: FakeVerifier, clock: FakeClock
) -> None:
    verifier.allow(ADMIN_JWT, _admin(clock))
    sync = _service(gateway, graph, verifier, clock)
    await sync.remember_admin(ADMIN_JWT)
    gateway.script("GET", "admin/users", GatewayReply(status=403, body=b"{}"))

    await SyncScheduler(sync=sync, clock=clock, interval_seconds=INTERVAL).run_once()

    assert sync.status().last_error == "gateway answered 403"
    assert sync.status().last_ok_at is None


@pytest.mark.anyio
async def test_scheduler_run_once_swallows_portal_errors(
    gateway: FakeGateway,
    graph: FakeGraph,
    verifier: FakeVerifier,
    clock: FakeClock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    sync = _service(gateway, graph, verifier, clock)

    async def boom() -> None:
        raise PortalError("down")

    sync.run_scheduled = boom  # type: ignore[method-assign]  # pyright: ignore[reportAttributeAccessIssue]
    await SyncScheduler(sync=sync, clock=clock, interval_seconds=INTERVAL).run_once()

    assert "scheduled entra sync failed" in caplog.text


@pytest.mark.anyio
async def test_scheduler_loop_sleeps_interval_with_ten_percent_jitter_until_stopped(
    gateway: FakeGateway, graph: FakeGraph, verifier: FakeVerifier, clock: FakeClock
) -> None:
    sync = _service(gateway, graph, verifier, clock)
    scheduler = SyncScheduler(sync=sync, clock=clock, interval_seconds=INTERVAL)
    runs = 0

    async def counted() -> None:
        nonlocal runs
        runs += 1
        if runs == 5:
            scheduler.stop()

    sync.run_scheduled = counted  # type: ignore[method-assign]  # pyright: ignore[reportAttributeAccessIssue]
    await scheduler.run_forever()

    assert runs == 5
    assert len(clock.sleeps) == 5
    assert all(INTERVAL * 0.9 <= s <= INTERVAL * 1.1 for s in clock.sleeps)
    assert len(set(clock.sleeps)) > 1
    assert sync.status().next_run_at is None


@pytest.mark.anyio
async def test_scheduler_interval_zero_never_runs(
    gateway: FakeGateway, graph: FakeGraph, verifier: FakeVerifier, clock: FakeClock
) -> None:
    sync = _service(gateway, graph, verifier, clock)

    await SyncScheduler(sync=sync, clock=clock, interval_seconds=0).run_forever()

    assert clock.sleeps == []


@pytest.mark.anyio
async def test_sync_status_without_graph_is_disabled_and_sync_is_503(
    gateway: FakeGateway, graph: FakeGraph, verifier: FakeVerifier, clock: FakeClock
) -> None:
    sync = _service(gateway, graph, verifier, clock, configured=False)

    reply = await sync.sync_users(PortalSyncRequest(emails=(ALICE,)), ADMIN_JWT)

    assert reply.status == 503
    assert json.loads(reply.body)["error"]["code"] == "not_configured"
    assert (sync.status().enabled, sync.status().graph_configured) == (False, False)
    assert gateway.calls == []


@pytest.mark.anyio
async def test_self_sync_due_on_first_visit_then_only_after_the_interval(
    gateway: FakeGateway, graph: FakeGraph, verifier: FakeVerifier, clock: FakeClock
) -> None:
    graph.add(GraphUser(email=ALICE, display_name=None, groups=()))
    sync = _service(gateway, graph, verifier, clock)
    assert sync.self_sync_due(ALICE, provisioned=False) is True  # never synced

    await sync.self_sync(ALICE, "portal-jwt")
    clock.advance(INTERVAL - 1)
    early = sync.self_sync_due("ALICE@example.com ", provisioned=False)
    clock.advance(1)

    assert early is False
    assert sync.self_sync_due(ALICE, provisioned=False) is True
    assert sync.self_sync_due(ALICE, provisioned=True) is True


@pytest.mark.anyio
async def test_self_sync_unknown_user_makes_no_plugin_call_and_unreachable_is_swallowed(
    gateway: FakeGateway, graph: FakeGraph, verifier: FakeVerifier, clock: FakeClock
) -> None:
    sync = _service(gateway, graph, verifier, clock)
    await sync.self_sync(ALICE, "portal-jwt")
    graph.add(GraphUser(email=ALICE, display_name=None, groups=()))
    gateway.unreachable = True

    await sync.self_sync(ALICE, "portal-jwt")

    assert [c.path for c in gateway.calls] == ["me/entra-groups"]
