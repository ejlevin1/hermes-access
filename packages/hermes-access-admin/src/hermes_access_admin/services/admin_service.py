"""``AdminService``: implements ``AdminApi`` over the ports (stub; the admin lane implements it)."""

from __future__ import annotations

from datetime import datetime

from hermes_access_client.ports import Clock, PolicyEngine

from hermes_access_admin.domain.changes import Actor, ChangeSet
from hermes_access_admin.domain.reports import (
    AppRecord,
    AuditEntry,
    ChangeResult,
    CheckRequest,
    CheckResult,
    DoctorReport,
    EntityKind,
    EntityRecord,
    ImpactReport,
    PolicyRecord,
    PolicyTestResult,
    PublishResult,
    SyncReport,
)
from hermes_access_admin.ports import AccessRepository, HermesInventory, SnapshotSink

_LANE = "admin lane"


class AdminService:
    """The one writer of access data. See ``AdminApi`` for the semantics of each method."""

    def __init__(
        self,
        *,
        repository: AccessRepository,
        sinks: tuple[SnapshotSink, ...],
        inventory: HermesInventory,
        engine: PolicyEngine,
        clock: Clock,
    ) -> None:
        self._repository = repository
        self._sinks = sinks
        self._inventory = inventory
        self._engine = engine
        self._clock = clock

    def sync(self) -> SyncReport:
        """See ``AdminApi.sync``."""
        raise NotImplementedError(_LANE)

    def list_entities(self, kind: EntityKind) -> tuple[EntityRecord, ...]:
        """See ``AdminApi.list_entities``."""
        raise NotImplementedError(_LANE)

    def show_entity(self, kind: EntityKind, id: str) -> EntityRecord:
        """See ``AdminApi.show_entity``."""
        raise NotImplementedError(_LANE)

    def apply(self, change: ChangeSet, *, dry_run: bool, actor: Actor, reason: str) -> ChangeResult:
        """See ``AdminApi.apply``."""
        raise NotImplementedError(_LANE)

    def impact(self, change: ChangeSet) -> ImpactReport:
        """See ``AdminApi.impact``."""
        raise NotImplementedError(_LANE)

    def list_policies(self) -> tuple[PolicyRecord, ...]:
        """See ``AdminApi.list_policies``."""
        raise NotImplementedError(_LANE)

    def show_policy(self, id: str) -> PolicyRecord:
        """See ``AdminApi.show_policy``."""
        raise NotImplementedError(_LANE)

    def run_policy_tests(self, policy_id: str | None) -> tuple[PolicyTestResult, ...]:
        """See ``AdminApi.run_policy_tests``."""
        raise NotImplementedError(_LANE)

    def check(self, req: CheckRequest) -> CheckResult:
        """See ``AdminApi.check``."""
        raise NotImplementedError(_LANE)

    def audit(self, since: datetime | None, who: str | None) -> tuple[AuditEntry, ...]:
        """See ``AdminApi.audit``."""
        raise NotImplementedError(_LANE)

    def publish(self) -> PublishResult:
        """See ``AdminApi.publish``."""
        raise NotImplementedError(_LANE)

    def doctor(self) -> DoctorReport:
        """See ``AdminApi.doctor``."""
        raise NotImplementedError(_LANE)

    def list_apps(self) -> tuple[AppRecord, ...]:
        """See ``AdminApi.list_apps``."""
        raise NotImplementedError(_LANE)

    def show_app(self, name: str) -> AppRecord:
        """See ``AdminApi.show_app``."""
        raise NotImplementedError(_LANE)
