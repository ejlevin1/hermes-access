"""``AdminApi``: the admin facade the CLI and the plugin call (``AdminService`` implements it).

Semantics (binding): every write goes through ``apply``; deny by default and forbid beats permit everywhere
(``check`` decides through the client's ``PolicyEngine``, the same engine apps use); ``apply`` validates the
change, runs every app's policy tests on the would-be state and refuses (``applied`` False) when one fails,
reports the impact, writes atomically, audits, and publishes. ``dry_run`` does all of that except the write.
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from hermes_access_admin.domain.changes import Actor, ChangeSet
from hermes_access_admin.domain.records import LinkRecord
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
    ProvisionResult,
    PublishResult,
    SyncReport,
    UserView,
)


class AdminApi(Protocol):
    """Every admin use case."""

    def sync(self) -> SyncReport:
        """Upsert profiles/boards found in the Hermes home and remove vanished ones; publishes on change."""
        ...

    def list_entities(self, kind: EntityKind) -> tuple[EntityRecord, ...]:
        """Stored entities of one kind, sorted by id."""
        ...

    def show_entity(self, kind: EntityKind, id: str) -> EntityRecord:
        """One entity; ``NotFoundError`` when absent."""
        ...

    def apply(
        self,
        change: ChangeSet,
        *,
        dry_run: bool,
        actor: Actor,
        reason: str,
        expected_generation: int | None = None,
    ) -> ChangeResult:
        """Validate, test, report impact, then (unless ``dry_run`` or a test fails) write, audit and
        publish. ``expected_generation`` set and the store moved: ``GenerationMovedError`` (no write)."""
        ...

    def impact(self, change: ChangeSet) -> ImpactReport:
        """Decisions ``change`` would flip (no write)."""
        ...

    def list_policies(self) -> tuple[PolicyRecord, ...]:
        """Every stored policy, enabled or not."""
        ...

    def show_policy(self, id: str) -> PolicyRecord:
        """One policy; ``NotFoundError`` when absent."""
        ...

    def run_policy_tests(self, policy_id: str | None) -> tuple[PolicyTestResult, ...]:
        """Run every app's manifest tests (only those whose decision ``policy_id`` takes part in, when
        given)."""
        ...

    def check(self, req: CheckRequest) -> CheckResult:
        """Decide one request against the store's current state."""
        ...

    def audit(self, since: datetime | None, who: str | None) -> tuple[AuditEntry, ...]:
        """Audit entries, newest first."""
        ...

    def publish(self) -> PublishResult:
        """Build Snapshot v1 from the store and write it to every sink."""
        ...

    def doctor(self) -> DoctorReport:
        """Store, schema, policies, sinks/source and snapshot freshness checks."""
        ...

    def list_apps(self) -> tuple[AppRecord, ...]:
        """Registered apps."""
        ...

    def show_app(self, name: str) -> AppRecord:
        """One app; ``NotFoundError`` when absent."""
        ...

    def provision(self, email: str, *, name: str | None, actor: Actor) -> ProvisionResult:
        """First visit of ``email``: create (or activate an invited user) and apply Default roles once,
        bumping the generation only then; otherwise only ``touch_user``. Disabled users are returned as is."""
        ...

    def user_view(self, email: str) -> UserView:
        """One user with direct roles and groups; ``NotFoundError`` when absent."""
        ...

    def list_users(self) -> tuple[UserView, ...]:
        """Every user, sorted by email."""
        ...

    def list_links(self) -> tuple[LinkRecord, ...]:
        """Every landing link, by position."""
        ...

    def visible_links(self, email: str) -> tuple[LinkRecord, ...]:
        """The links ``email`` may see (none for unknown or non-active users)."""
        ...

    def default_roles(self) -> tuple[str, ...]:
        """The Default roles new users get on first activation."""
        ...

    def generation(self) -> int:
        """The store's current generation."""
        ...
