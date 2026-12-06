"""Entra sync: Graph groups -> the plugin (``POST admin/sync/entra``, ``POST me/entra-groups``)."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Final

from hermes_access_client.domain.access_api import EntraGroupBody, EntraGroupsRequest
from hermes_access_client.domain.access_api_admin import (
    EntraSyncRequest,
    EntraSyncResponse,
    EntraSyncUser,
    UsersResponse,
)
from hermes_access_client.domain.ids import user_id
from pydantic import ValidationError

from hermes_access_portal.domain.errors import GatewayUnreachableError, GraphUnavailableError
from hermes_access_portal.domain.records import GatewayReply, GraphUser, VerifiedIdentity
from hermes_access_portal.domain.wire import PortalSyncRequest, PortalSyncResult, PortalSyncStatus, SyncIssue
from hermes_access_portal.ports import ClockPort, GatewayPort, GraphPort, JwtVerifierPort
from hermes_access_portal.services.replies import (
    error_reply,
    jwt_invalid_reply,
    unreachable_reply,
)

logger = logging.getLogger(__name__)

BATCH_SIZE: Final = 50
SESSION_MARGIN: Final = timedelta(minutes=5)
"""The remembered admin JWT is dropped this long before its ``exp``."""


@dataclass(frozen=True, slots=True)
class AdminSession:
    """The latest verified admin JWT (memory only; never logged or returned)."""

    jwt: str = field(repr=False)
    exp: datetime


@dataclass(slots=True)
class _Outcome:
    """What one run collected before talking to the plugin."""

    users: list[EntraSyncUser] = field(default_factory=lambda: [])
    skipped: list[SyncIssue] = field(default_factory=lambda: [])
    failed: list[SyncIssue] = field(default_factory=lambda: [])
    synced: int = 0


@dataclass(slots=True)
class _State:
    last_run_at: datetime | None = None
    last_ok_at: datetime | None = None
    next_run_at: datetime | None = None
    last_error: str | None = None


def _groups(user: GraphUser) -> tuple[EntraGroupBody, ...]:
    return tuple(EntraGroupBody(id=g.id, name=g.name) for g in user.groups)


class SyncService:
    """Runs admin and self syncs and keeps the status the admin UI shows."""

    def __init__(  # noqa: PLR0913 - ports plus the two settings the composition root hands over
        self,
        *,
        gateway: GatewayPort,
        graph: GraphPort,
        verifier: JwtVerifierPort,
        clock: ClockPort,
        interval_seconds: int,
        graph_configured: bool = True,
    ) -> None:
        self._gateway = gateway
        self._graph = graph
        self._verifier = verifier
        self._clock = clock
        self._interval_seconds = interval_seconds
        self._graph_configured = graph_configured
        self._state = _State()
        self._session: AdminSession | None = None
        self._self_synced: dict[str, datetime] = {}

    # -- admin session -------------------------------------------------------------------------
    async def remember_admin(self, jwt: str) -> None:
        """Keep ``jwt`` for the scheduler when it verifies for the admin AUD and outlives the current one."""
        if not self._graph_configured:
            return
        identity = await self._verifier.verify(jwt)
        if identity is None or identity.aud != "admin":
            return
        if self._session is None or identity.exp >= self._session.exp:
            self._session = AdminSession(jwt=jwt, exp=identity.exp)

    async def verify(self, jwt: str) -> VerifiedIdentity | None:
        """The local verification of ``jwt`` (used by the landing page to key its links cache)."""
        return await self._verifier.verify(jwt)

    def _live_session(self) -> AdminSession | None:
        if self._session is not None and self._clock.now() >= self._session.exp - SESSION_MARGIN:
            logger.info("admin session for the entra scheduler expired; dropped")
            self._session = None
        return self._session

    # -- status --------------------------------------------------------------------------------
    def status(self) -> PortalSyncStatus:
        """``GET /admin/api/sync/status``."""
        return PortalSyncStatus(
            enabled=self._graph_configured and self._interval_seconds > 0,
            graph_configured=self._graph_configured,
            admin_session=self._live_session() is not None,
            interval_seconds=self._interval_seconds,
            last_run_at=self._state.last_run_at,
            last_ok_at=self._state.last_ok_at,
            next_run_at=self._state.next_run_at,
            last_error=self._state.last_error,
        )

    def note_next_run(self, at: datetime | None) -> None:
        """The scheduler tells when its next run is due."""
        self._state.next_run_at = at

    def _record(self, error: str | None) -> None:
        now = self._clock.now()
        self._state.last_run_at = now
        self._state.last_error = error
        if error is None:
            self._state.last_ok_at = now

    # -- self sync -----------------------------------------------------------------------------
    def self_sync_due(self, email: str, *, provisioned: bool) -> bool:
        """First visit, or the caller's last self-sync is older than the interval."""
        if not self._graph_configured:
            return False
        if provisioned:
            return True
        last = self._self_synced.get(user_id(email))
        if self._interval_seconds <= 0:
            return False
        return last is None or (self._clock.now() - last).total_seconds() >= self._interval_seconds

    async def self_sync(self, email: str, jwt: str) -> None:
        """Push the caller's own Graph groups to ``POST me/entra-groups``; logs, never raises."""
        if not self._graph_configured:
            return
        self._self_synced[user_id(email)] = self._clock.now()
        try:
            user = await self._graph.groups_for(email)
            if user is None:
                logger.info("self sync skipped: not_in_directory")
                return
            body = EntraGroupsRequest(display_name=user.display_name, groups=_groups(user))
            reply = await self._gateway.forward(
                "POST", "me/entra-groups", (), body.model_dump_json().encode(), jwt
            )
        except (GraphUnavailableError, GatewayUnreachableError) as exc:
            logger.warning("self sync failed: %s", type(exc).__name__)
            return
        if reply.status >= 300:  # noqa: PLR2004
            logger.warning("self sync: plugin answered %s", reply.status)

    # -- admin / scheduled sync ----------------------------------------------------------------
    async def sync_users(self, request: PortalSyncRequest, jwt: str | None) -> GatewayReply:
        """``POST /admin/api/sync/entra``: a ``PortalSyncResult`` (or an error) as a reply."""
        if jwt is None:
            return jwt_invalid_reply()
        if not self._graph_configured:
            return error_reply(503, "not_configured", "Entra sync is not configured")
        return await self._run(request.emails, jwt)

    async def run_scheduled(self) -> None:
        """One background run over every non-disabled user (needs a remembered admin session)."""
        session = self._live_session()
        if not self._graph_configured or session is None:
            logger.info("entra sync skipped: no admin session")
            return
        await self._run((), session.jwt)

    async def _run(self, emails: tuple[str, ...], jwt: str) -> GatewayReply:
        targets = emails or await self._all_emails(jwt)
        if isinstance(targets, GatewayReply):
            return self._failed(targets)
        outcome = await self._collect(targets)
        failure = await self._push(outcome, jwt)
        if failure is not None:
            return self._failed(failure)
        await self.remember_admin(jwt)
        self._record(None if not outcome.failed else f"{len(outcome.failed)} users failed")
        result = PortalSyncResult(
            synced=outcome.synced, skipped=tuple(outcome.skipped), failed=tuple(outcome.failed)
        )
        return GatewayReply(status=200, body=result.model_dump_json().encode())

    def _failed(self, reply: GatewayReply) -> GatewayReply:
        self._record(f"gateway answered {reply.status}")
        return reply

    async def _all_emails(self, jwt: str) -> tuple[str, ...] | GatewayReply:
        try:
            reply = await self._gateway.forward("GET", "admin/users", (), None, jwt)
        except GatewayUnreachableError:
            return unreachable_reply()
        if reply.status != 200:  # noqa: PLR2004
            return reply
        try:
            users = UsersResponse.model_validate_json(reply.body)
        except ValidationError:
            return error_reply(502, "gateway_error", "the gateway answered with an unexpected body")
        return tuple(u.email for u in users.users if u.state != "disabled")

    async def _collect(self, emails: tuple[str, ...]) -> _Outcome:
        outcome = _Outcome()
        for email in emails:
            try:
                user = await self._graph.groups_for(email)
            except GraphUnavailableError:
                outcome.failed.append(SyncIssue(email=email, reason="graph_unavailable"))
                continue
            if user is None:
                outcome.skipped.append(SyncIssue(email=email, reason="not_in_directory"))
                continue
            outcome.users.append(
                EntraSyncUser(email=email, display_name=user.display_name, groups=_groups(user))
            )
        return outcome

    async def _push(self, outcome: _Outcome, jwt: str) -> GatewayReply | None:
        """Post the collected users in batches; a non-2xx reply or an unreachable gateway ends the run."""
        for start in range(0, len(outcome.users), BATCH_SIZE):
            batch = tuple(outcome.users[start : start + BATCH_SIZE])
            body = EntraSyncRequest(users=batch).model_dump_json().encode()
            try:
                reply = await self._gateway.forward("POST", "admin/sync/entra", (), body, jwt)
            except GatewayUnreachableError:
                return unreachable_reply()
            if not 200 <= reply.status < 300:  # noqa: PLR2004
                return reply
            outcome.synced += _synced_count(reply, len(batch))
        return None


def _synced_count(reply: GatewayReply, fallback: int) -> int:
    try:
        parsed = EntraSyncResponse.model_validate_json(reply.body)
    except ValidationError:
        return fallback
    return parsed.users if "users" in parsed.model_fields_set else fallback
