"""``InMemoryAdmin``: an in-memory ``AdminApi`` that records its calls (the CLI tests' fake)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from hermes_access_admin.domain.changes import Actor, ChangeSet
from hermes_access_admin.domain.records import LinkRecord
from hermes_access_admin.domain.reports import (
    AppRecord,
    AuditEntry,
    ChangeResult,
    CheckRequest,
    CheckResult,
    DoctorCheck,
    DoctorReport,
    EntityKind,
    EntityRecord,
    ImpactEntry,
    ImpactReport,
    PolicyRecord,
    PolicyTestResult,
    ProvisionResult,
    PublishResult,
    SyncReport,
    UserView,
)
from hermes_access_client.domain.refs import ActionRef, EntityRef

MOMENT = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
ALICE = EntityRef("Hermes::User", "alice@example.com")
_PERMIT_ALL = "permit(principal, action, resource);"


@dataclass(frozen=True, slots=True, kw_only=True)
class AppliedChange:
    """One recorded ``apply`` call."""

    change: ChangeSet
    dry_run: bool
    actor: Actor
    reason: str


class InMemoryAdmin:
    """Canned answers; ``healthy`` False makes policy tests and doctor fail."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.applies: list[AppliedChange] = []
        self.checked: list[CheckRequest] = []
        self.audits: list[tuple[datetime | None, str | None]] = []
        self.impacted: list[ChangeSet] = []
        self.test_ids: list[str | None] = []
        self.healthy = True
        self.refuse: Exception | None = None
        self.expected: list[int | None] = []
        self.provisioned: list[Actor] = []
        self.defaults: tuple[str, ...] = ("member",)

    def written(self) -> bool:
        """True when any call could have written (a real ``apply`` or ``publish``)."""
        return "publish" in self.calls or any(not a.dry_run for a in self.applies)

    def sync(self) -> SyncReport:
        self.calls.append("sync")
        return SyncReport(added=(EntityRef("Hermes::Profile", "assistant"),), unchanged=2, generation=3)

    def list_entities(self, kind: EntityKind) -> tuple[EntityRecord, ...]:
        self.calls.append(f"list_entities:{kind}")
        return (EntityRecord(ref=ALICE, attrs={"tier": "gold"}),)

    def show_entity(self, kind: EntityKind, id: str) -> EntityRecord:
        self.calls.append(f"show_entity:{kind}:{id}")
        return EntityRecord(ref=ALICE, attrs={"tier": "gold"}, parents=(EntityRef("Hermes::Role", "admin"),))

    def apply(
        self,
        change: ChangeSet,
        *,
        dry_run: bool,
        actor: Actor,
        reason: str,
        expected_generation: int | None = None,
    ) -> ChangeResult:
        self.calls.append("apply")
        self.expected.append(expected_generation)
        if self.refuse is not None:
            raise self.refuse
        self.applies.append(AppliedChange(change=change, dry_run=dry_run, actor=actor, reason=reason))
        entry = ImpactEntry(
            principal="alice@example.com",
            action=ActionRef("Hermes", "profile.view"),
            resource=EntityRef("Hermes::Profile", "assistant"),
            before=False,
            after=True,
        )
        test = PolicyTestResult(app="example-app", name="t1", expect="allow", passed=self.healthy)
        written = not dry_run and self.healthy
        return ChangeResult(
            impact=ImpactReport(gained=(entry,), evaluated=4),
            tests=(test,),
            generation=7 if written else None,
            applied=written,
        )

    def impact(self, change: ChangeSet) -> ImpactReport:
        self.calls.append("impact")
        self.impacted.append(change)
        return ImpactReport(evaluated=1)

    def list_policies(self) -> tuple[PolicyRecord, ...]:
        self.calls.append("list_policies")
        return (PolicyRecord(id="p1", text=_PERMIT_ALL, owner="admin"),)

    def show_policy(self, id: str) -> PolicyRecord:
        self.calls.append(f"show_policy:{id}")
        return PolicyRecord(id=id, text=_PERMIT_ALL, owner="admin", enabled=False)

    def run_policy_tests(self, policy_id: str | None) -> tuple[PolicyTestResult, ...]:
        self.calls.append("run_policy_tests")
        self.test_ids.append(policy_id)
        return (PolicyTestResult(app="example-app", name="t1", expect="deny", passed=self.healthy),)

    def check(self, req: CheckRequest) -> CheckResult:
        self.calls.append("check")
        self.checked.append(req)
        return CheckResult(allow=False, policy_ids=("forbid-guests",), generation=5)

    def audit(self, since: datetime | None, who: str | None) -> tuple[AuditEntry, ...]:
        self.calls.append("audit")
        self.audits.append((since, who))
        entry = AuditEntry(
            at=MOMENT,
            actor=Actor(kind="cli", name="op"),
            reason="why",
            change=ChangeSet(ops=()),
            generation=2,
            outcome="applied",
        )
        return (entry,)

    def publish(self) -> PublishResult:
        self.calls.append("publish")
        return PublishResult(
            generation=7, published_at=MOMENT, sinks=("snap.json",), policy_count=2, entity_count=4
        )

    def doctor(self) -> DoctorReport:
        self.calls.append("doctor")
        return DoctorReport(checks=(DoctorCheck(name="store", ok=self.healthy, detail="fine"),))

    def list_apps(self) -> tuple[AppRecord, ...]:
        self.calls.append("list_apps")
        return (AppRecord(name="example-app", namespace="ExampleApp", manifest_json="{}"),)

    def show_app(self, name: str) -> AppRecord:
        self.calls.append(f"show_app:{name}")
        return AppRecord(name=name, namespace="ExampleApp", manifest_json="{}")

    def provision(self, email: str, *, name: str | None, actor: Actor) -> ProvisionResult:
        self.calls.append(f"provision:{email}")
        self.provisioned.append(actor)
        return ProvisionResult(user=UserView(email=email, state="active", name=name), provisioned=True)

    def user_view(self, email: str) -> UserView:
        self.calls.append(f"user_view:{email}")
        return UserView(email=email, state="active", roles=("member",))

    def list_users(self) -> tuple[UserView, ...]:
        self.calls.append("list_users")
        return (UserView(email="alice@example.com", state="active", roles=("member",)),)

    def list_links(self) -> tuple[LinkRecord, ...]:
        self.calls.append("list_links")
        return (LinkRecord(id="docs", title="Docs", url="https://example.com/docs"),)

    def visible_links(self, email: str) -> tuple[LinkRecord, ...]:
        self.calls.append(f"visible_links:{email}")
        return self.list_links()

    def default_roles(self) -> tuple[str, ...]:
        self.calls.append("default_roles")
        return self.defaults

    def generation(self) -> int:
        self.calls.append("generation")
        return 7
