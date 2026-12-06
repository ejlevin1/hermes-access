"""Result types of the admin API (frozen dataclasses; the CLI renders them, the plugin serialises them)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from hermes_access_client.domain.refs import ActionRef, CedarValue, EntityRef

from hermes_access_admin.domain.changes import Actor, ChangeSet
from hermes_access_admin.domain.records import (
    OWNER_ADMIN,
    EntityOwner,
    LinkRecord,
    MembershipOwner,
    UserInfo,
    UserState,
)

EntityKind = Literal["user", "group", "role", "profile", "board"]
"""The ``Hermes::`` entity kinds the admin lists (``Hermes::User`` -> ``user``)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class EntityRecord:
    """A stored entity with its attributes and direct parents."""

    ref: EntityRef
    attrs: Mapping[str, CedarValue] = field(default_factory=dict[str, CedarValue])
    parents: tuple[EntityRef, ...] = ()
    gone: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class PolicyRecord:
    """A stored policy. ``owner`` is ``admin`` or an app name; disabled policies are never published."""

    id: str
    text: str
    owner: str
    enabled: bool = True


@dataclass(frozen=True, slots=True, kw_only=True)
class AppRecord:
    """A registered app with its manifest as JSON text (parse with ``parse_manifest``)."""

    name: str
    namespace: str
    manifest_json: str


@dataclass(frozen=True, slots=True, kw_only=True)
class StoreState:
    """Everything in the store at one generation (what publish, impact and check evaluate)."""

    generation: int
    entities: tuple[EntityRecord, ...] = ()
    policies: tuple[PolicyRecord, ...] = ()
    apps: tuple[AppRecord, ...] = ()
    users: tuple[UserInfo, ...] = ()
    entity_owners: tuple[EntityOwner, ...] = ()
    membership_owners: tuple[MembershipOwner, ...] = ()
    default_roles: tuple[str, ...] = ()
    links: tuple[LinkRecord, ...] = ()

    def user(self, email: str) -> UserInfo | None:
        """The v2 info of ``email`` (already lower-case), None when the store has none."""
        return next((u for u in self.users if u.email == email), None)

    def owner_of(self, ref: EntityRef) -> str:
        """The owner of a user/group/role row (``admin`` when none is recorded)."""
        return next((o.owner for o in self.entity_owners if o.ref == ref), OWNER_ADMIN)

    def membership_owner(self, member: EntityRef, parent: EntityRef) -> str:
        """The owner of the ``member`` -> ``parent`` edge (``admin`` when none is recorded)."""
        return next(
            (o.owner for o in self.membership_owners if o.member == member and o.parent == parent),
            OWNER_ADMIN,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ImpactEntry:
    """One (user, action, resource) whose decision a change flips."""

    principal: str
    action: ActionRef
    resource: EntityRef
    before: bool
    after: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class ImpactReport:
    """Decisions a change would flip, over every known user x Hermes action x resource (and app tests)."""

    gained: tuple[ImpactEntry, ...] = ()
    lost: tuple[ImpactEntry, ...] = ()
    evaluated: int = 0

    @property
    def changed(self) -> bool:
        """True if any decision flips."""
        return bool(self.gained or self.lost)


@dataclass(frozen=True, slots=True, kw_only=True)
class PolicyTestResult:
    """The outcome of one manifest policy test (``app`` owns it)."""

    app: str
    name: str
    expect: Literal["allow", "deny"]
    passed: bool
    reasons: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class ChangeResult:
    """What ``apply`` did: the impact, the policy tests on the new state, the generation (None when nothing
    was written: dry run or rejected) and whether it was applied."""

    impact: ImpactReport
    tests: tuple[PolicyTestResult, ...]
    generation: int | None
    applied: bool
    published: bool = True


@dataclass(frozen=True, slots=True, kw_only=True)
class AuditEntry:
    """One audited write (including rejected ones: ``outcome`` says which)."""

    at: datetime
    actor: Actor
    reason: str
    change: ChangeSet
    generation: int | None
    outcome: Literal["applied", "rejected", "dry-run", "denied"]


@dataclass(frozen=True, slots=True, kw_only=True)
class SyncReport:
    """Profiles and boards ``sync`` found on disk vs the store."""

    added: tuple[EntityRef, ...] = ()
    removed: tuple[EntityRef, ...] = ()
    unchanged: int = 0
    generation: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckRequest:
    """An ad-hoc question for ``check`` (same semantics as the client's ``Request``; ``groups`` None =
    UNKNOWN)."""

    email: str
    groups: frozenset[str] | None
    action: ActionRef
    resource: EntityRef
    context: Mapping[str, str] = field(default_factory=dict[str, str])


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckResult:
    """The store's answer: ``allow``, the deciding policy ids, the generation evaluated and diagnostics."""

    allow: bool
    policy_ids: tuple[str, ...]
    generation: int
    errors: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class PublishResult:
    """A published snapshot: its generation, time, the sinks written and its size."""

    generation: int
    published_at: datetime
    sinks: tuple[str, ...]
    policy_count: int
    entity_count: int


@dataclass(frozen=True, slots=True, kw_only=True)
class DoctorCheck:
    """One health check of ``doctor``."""

    name: str
    ok: bool
    detail: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class DoctorReport:
    """All doctor checks; ``ok`` only when every check passed."""

    checks: tuple[DoctorCheck, ...]

    @property
    def ok(self) -> bool:
        """True when every check passed."""
        return all(c.ok for c in self.checks)


@dataclass(frozen=True, slots=True, kw_only=True)
class ValidationIssue:
    """One validation problem; ``subject`` names the policy id, test name or field."""

    code: str
    message: str
    subject: str | None = None
    severity: Literal["error", "warning"] = "error"


@dataclass(frozen=True, slots=True, kw_only=True)
class ValidationReport:
    """Offline validation result; ``ok`` when there are no issues."""

    issues: tuple[ValidationIssue, ...] = ()

    @property
    def errors(self) -> tuple[ValidationIssue, ...]:
        """The blocking issues."""
        return tuple(i for i in self.issues if i.severity == "error")

    @property
    def warnings(self) -> tuple[ValidationIssue, ...]:
        """Issues that do not block (unknown profiles/boards)."""
        return tuple(i for i in self.issues if i.severity == "warning")

    @property
    def ok(self) -> bool:
        """True when there are no blocking issues (warnings allowed)."""
        return not self.errors

    def messages(self) -> str:
        """One line per blocking issue, ``subject: message``."""
        return "; ".join(f"{i.subject}: {i.message}" if i.subject else i.message for i in self.errors)


@dataclass(frozen=True, slots=True, kw_only=True)
class InventoryItem:
    """A profile or board found on disk (``attrs`` defaults the store fills in on first sync)."""

    ref: EntityRef
    attrs: Mapping[str, CedarValue] = field(default_factory=dict[str, CedarValue])


@dataclass(frozen=True, slots=True, kw_only=True)
class StoreHealth:
    """What ``doctor`` needs to know about the store without reading it all."""

    path: str
    generation: int
    schema_version: int
    code_version: int
    writable: bool
    mode_ok: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class SinkStatus:
    """What ``doctor`` needs to know about one sink: its target, the published generation, file mode."""

    name: str
    generation: int | None
    mode_ok: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class UserView:
    """One user as the portal and ``user_view`` show it: info plus the ids of direct roles and groups."""

    email: str
    state: UserState
    name: str | None = None
    roles: tuple[str, ...] = ()
    groups: tuple[str, ...] = ()
    first_seen: datetime | None = None
    last_seen: datetime | None = None
    defaults_applied_at: datetime | None = None
    owner: str = OWNER_ADMIN


@dataclass(frozen=True, slots=True, kw_only=True)
class ProvisionResult:
    """What ``provision`` did: the user now, whether this call created or activated it (Default roles
    applied, generation bumped) and the new generation (None when it only touched ``last_seen``)."""

    user: UserView
    provisioned: bool
    generation: int | None = None
