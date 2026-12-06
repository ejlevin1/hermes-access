"""``AdminService``: implements ``AdminApi`` over the ports.

``apply``: change set -> validate -> policy tests -> impact -> (dry run stops here) -> one transaction ->
sync -> publish to every sink. A failed publish leaves the change committed; the next publish republishes.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from hermes_access_client.domain.ids import user_id
from hermes_access_client.domain.manifest_v2 import manifest_v1_view
from hermes_access_client.domain.refs import EntityRef
from hermes_access_client.domain.settings import AccessSettings
from hermes_access_client.ports import Clock, PolicyEngine

from hermes_access_admin.domain.changes import Actor, ChangeSet, ProvisionUser, RegisterApp
from hermes_access_admin.domain.errors import (
    AccessAdminError,
    GenerationMovedError,
    NotFoundError,
    PublishError,
    ValidationFailedError,
)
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
    InventoryItem,
    PolicyRecord,
    PolicyTestResult,
    ProvisionResult,
    PublishResult,
    StoreState,
    SyncReport,
    UserView,
)
from hermes_access_admin.ports import AccessRepository, HermesInventory, SnapshotSink
from hermes_access_admin.services.check import check_state
from hermes_access_admin.services.doctor import doctor_checks
from hermes_access_admin.services.grants.links import visible_links
from hermes_access_admin.services.impact import compute_impact
from hermes_access_admin.services.manifest_tests import run_state_tests
from hermes_access_admin.services.ownership import check_ownership, overridden
from hermes_access_admin.services.publisher import build_snapshot, stored_manifest
from hermes_access_admin.services.state_ops import apply_change, normalise, type_of
from hermes_access_admin.services.sync import plan_sync, report_for
from hermes_access_admin.services.user_views import (
    all_user_views,
    find_user,
    needs_provisioning,
    user_view_of,
)
from hermes_access_admin.services.validator import validate_manifest, validate_state

log = logging.getLogger(__name__)

SYNC_ACTOR = Actor(kind="cli", name="sync")
DENIAL_SAMPLE_EVERY = 10
_NO_CHANGE = ChangeSet(ops=())


class AdminService:
    """The one writer of access data. See ``AdminApi`` for the semantics of each method."""

    def __init__(  # noqa: PLR0913 - one keyword per port
        self,
        *,
        repository: AccessRepository,
        sinks: tuple[SnapshotSink, ...],
        inventory: HermesInventory,
        engine: PolicyEngine,
        clock: Clock,
        settings: AccessSettings,
    ) -> None:
        self._repository = repository
        self._sinks = sinks
        self._inventory = inventory
        self._engine = engine
        self._clock = clock
        self._settings = settings
        self._denials = 0

    # -- inventory -------------------------------------------------------------------------------------

    def _found(self) -> tuple[InventoryItem, ...]:
        return (*self._inventory.profiles(), *self._inventory.boards())

    def _sync_store(self) -> SyncReport:
        state = self._repository.load_state()
        found = self._found()
        plan = plan_sync(state, found)
        if not plan.ops:
            return report_for(plan, found, None)
        generation = self._repository.apply(plan, actor=SYNC_ACTOR, reason="inventory sync")
        return report_for(plan, found, generation)

    def sync(self) -> SyncReport:
        """See ``AdminApi.sync``."""
        report = self._sync_store()
        if report.generation is not None:
            self._publish_state()
        return report

    # -- reads -----------------------------------------------------------------------------------------

    def list_entities(self, kind: EntityKind) -> tuple[EntityRecord, ...]:
        """See ``AdminApi.list_entities``."""
        wanted = type_of(kind)
        return tuple(e for e in self._repository.load_state().entities if e.ref.type == wanted)

    def show_entity(self, kind: EntityKind, id: str) -> EntityRecord:
        """See ``AdminApi.show_entity``."""
        ref = normalise(EntityRef(type_of(kind), id))
        for entity in self._repository.load_state().entities:
            if entity.ref == ref:
                return entity
        raise NotFoundError(f"no such {kind}: {id}")

    def list_policies(self) -> tuple[PolicyRecord, ...]:
        """See ``AdminApi.list_policies``."""
        return self._repository.load_state().policies

    def show_policy(self, id: str) -> PolicyRecord:
        """See ``AdminApi.show_policy``."""
        for policy in self._repository.load_state().policies:
            if policy.id == id:
                return policy
        raise NotFoundError(f"no such policy: {id}")

    def list_apps(self) -> tuple[AppRecord, ...]:
        """See ``AdminApi.list_apps``."""
        return self._repository.load_state().apps

    def show_app(self, name: str) -> AppRecord:
        """See ``AdminApi.show_app``."""
        for app in self._repository.load_state().apps:
            if app.name == name:
                return app
        raise NotFoundError(f"no such app: {name}")

    def audit(self, since: datetime | None, who: str | None) -> tuple[AuditEntry, ...]:
        """See ``AdminApi.audit``."""
        return self._repository.audit(since, who)

    # -- changes ---------------------------------------------------------------------------------------

    def _validate(self, state: StoreState, change: ChangeSet) -> StoreState:
        """The would-be state; raises ``AccessAdminError`` (not found, conflict, invalid) naming the item."""
        after = apply_change(state, change)
        registered = tuple(stored_manifest(a) for a in state.apps)
        known = frozenset(e.ref for e in state.entities)
        problems = [
            f"manifest {op.manifest.app!r}: {report.messages()}"
            for op in change.ops
            if isinstance(op, RegisterApp)
            for report in [
                validate_manifest(
                    manifest_v1_view(op.manifest),
                    registered,
                    engine=self._engine,
                    known=known,
                    run_tests=False,
                )
            ]
            if not report.ok
        ]
        state_report = validate_state(after, engine=self._engine)
        if not state_report.ok:
            problems.append(state_report.messages())
        if problems:
            raise ValidationFailedError("; ".join(problems))
        return after

    def _reject(self, change: ChangeSet, actor: Actor, reason: str, why: str) -> None:
        entry = AuditEntry(
            at=self._now(),
            actor=actor,
            reason=f"{reason} [rejected: {why}]",
            change=change,
            generation=None,
            outcome="rejected",
        )
        self._repository.record(entry)

    def _now(self) -> datetime:
        return datetime.fromtimestamp(self._clock.now(), UTC)

    def impact(self, change: ChangeSet) -> ImpactReport:
        """See ``AdminApi.impact``."""
        state = self._repository.load_state()
        return compute_impact(state, self._validate(state, change), engine=self._engine)

    def apply(
        self,
        change: ChangeSet,
        *,
        dry_run: bool,
        actor: Actor,
        reason: str,
        expected_generation: int | None = None,
    ) -> ChangeResult:
        """See ``AdminApi.apply``."""
        state = self._repository.load_state()
        if expected_generation is not None and expected_generation != state.generation:
            raise GenerationMovedError(expected_generation, state.generation)
        try:
            for op in change.ops:
                check_ownership(state, op, actor)
            after = self._validate(state, change)
        except AccessAdminError as exc:
            if not dry_run:
                self._reject(change, actor, reason, str(exc))
            raise
        tests = run_state_tests(after, self._engine)
        impact = compute_impact(state, after, engine=self._engine)
        failed = [t for t in tests if not t.passed]
        if dry_run or failed:
            if failed and not dry_run:
                self._reject(
                    change, actor, reason, f"policy tests failed: {', '.join(t.name for t in failed)}"
                )
            return ChangeResult(impact=impact, tests=tests, generation=None, applied=False)
        used = overridden(state, change, actor)
        if used:
            reason = f"{reason} [override: {actor.override_reason}; {', '.join(used)}]"
        generation = self._repository.apply(change, actor=actor, reason=reason)
        published = self._publish_after_write()
        return ChangeResult(
            impact=impact, tests=tests, generation=generation, applied=True, published=published
        )

    def _publish_after_write(self) -> bool:
        """Sync + publish after a committed write; a failure is logged, the change stays committed."""
        try:
            self._sync_store()
            self._publish_state()
        except PublishError:
            log.warning(
                "publish failed; the change is committed and the next publish republishes", exc_info=True
            )
            return False
        return True

    # -- policies, check -------------------------------------------------------------------------------

    def run_policy_tests(self, policy_id: str | None) -> tuple[PolicyTestResult, ...]:
        """See ``AdminApi.run_policy_tests``."""
        return run_state_tests(self._repository.load_state(), self._engine, policy_id=policy_id)

    def check(self, req: CheckRequest) -> CheckResult:
        """See ``AdminApi.check``."""
        result = check_state(self._repository.load_state(), req, self._engine)
        if not result.allow:
            self._log_denial(req, result)
        return result

    def _log_denial(self, req: CheckRequest, result: CheckResult) -> None:
        mode = self._settings.audit.log_denials
        self._denials += 1
        if mode == "none" or (mode == "sample" and self._denials % DENIAL_SAMPLE_EVERY != 1):
            return
        why = (
            f"deny {req.email} {req.action} on {req.resource} by {', '.join(result.policy_ids) or 'default'}"
        )
        self._repository.record(
            AuditEntry(
                at=self._now(),
                actor=Actor(kind="cli", name="check"),
                reason=why,
                change=_NO_CHANGE,
                generation=result.generation,
                outcome="denied",
            )
        )

    # -- publish, doctor -------------------------------------------------------------------------------

    def _publish_state(self) -> PublishResult:
        state = self._repository.load_state()
        snapshot = build_snapshot(state, published_at=self._now())
        report = validate_state(state, engine=self._engine)
        if not report.ok:
            raise PublishError(f"generation {state.generation} does not validate: {report.messages()}")
        names = tuple(sink.publish(snapshot) for sink in self._sinks)
        return PublishResult(
            generation=snapshot.generation,
            published_at=snapshot.published_at,
            sinks=names,
            policy_count=len(snapshot.policies),
            entity_count=len(snapshot.entities),
        )

    def publish(self) -> PublishResult:
        """See ``AdminApi.publish``."""
        self._sync_store()
        return self._publish_state()

    def doctor(self) -> DoctorReport:
        """See ``AdminApi.doctor``."""
        health = self._repository.health()
        statuses = tuple(sink.status() for sink in self._sinks)
        return DoctorReport(checks=doctor_checks(self._settings, health, statuses))

    # -- users, links (store v2) -----------------------------------------------------------------------

    def provision(self, email: str, *, name: str | None, actor: Actor) -> ProvisionResult:
        """See ``AdminApi.provision``."""
        state = self._repository.load_state()
        view = find_user(state, email)
        if view is not None and view.state == "disabled":
            return ProvisionResult(user=view, provisioned=False)
        if not needs_provisioning(state, email):
            self._repository.touch_user(user_id(email), self._now())
            return ProvisionResult(user=user_view_of(self._repository.load_state(), email), provisioned=False)
        change = ChangeSet(ops=(ProvisionUser(email=email, name=name, state="active", at=self._now()),))
        result = self.apply(change, dry_run=False, actor=actor, reason="first visit")
        if not result.applied:
            raise ValidationFailedError(f"cannot provision {email}: policy tests fail on the new state")
        user = user_view_of(self._repository.load_state(), email)
        return ProvisionResult(user=user, provisioned=True, generation=result.generation)

    def user_view(self, email: str) -> UserView:
        """See ``AdminApi.user_view``."""
        return user_view_of(self._repository.load_state(), email)

    def list_users(self) -> tuple[UserView, ...]:
        """See ``AdminApi.list_users``."""
        return all_user_views(self._repository.load_state())

    def visible_links(self, email: str) -> tuple[LinkRecord, ...]:
        """See ``AdminApi.visible_links``."""
        return visible_links(self._repository.load_state(), email)

    def list_links(self) -> tuple[LinkRecord, ...]:
        """See ``AdminApi.list_links``."""
        return self._repository.load_state().links

    def default_roles(self) -> tuple[str, ...]:
        """See ``AdminApi.default_roles``."""
        return self._repository.load_state().default_roles

    def generation(self) -> int:
        """See ``AdminApi.generation``."""
        return self._repository.load_state().generation
