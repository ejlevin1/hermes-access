"""Admin bodies of the ``/access/v1`` HTTP API (``/access/v1/admin/...``; re-exported by ``access_api``)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal, TypeAlias

from pydantic import BaseModel, Field

from hermes_access_client.domain.access_api_ops import API_STRICT, ApiOp, EntityRefBody

UserStateName: TypeAlias = Literal["invited", "active", "disabled"]
Email: TypeAlias = Annotated[str, Field(min_length=3, max_length=320)]


class EntraGroupBody(BaseModel):
    """An Entra group: object id and display name."""

    model_config = API_STRICT

    id: str = Field(min_length=1, max_length=128)
    name: str = Field(max_length=256)


class UserBody(BaseModel):
    """One user (admin views)."""

    model_config = API_STRICT

    email: str
    name: str | None = None
    state: UserStateName
    roles: tuple[str, ...] = ()
    groups: tuple[str, ...] = ()
    first_seen: datetime | None = None
    last_seen: datetime | None = None
    defaults_applied_at: datetime | None = None
    owner: str = "admin"


class UsersResponse(BaseModel):
    """``GET admin/users``."""

    model_config = API_STRICT

    users: tuple[UserBody, ...] = ()


class RoleBody(BaseModel):
    """A role with its parent roles and owner."""

    model_config = API_STRICT

    id: str
    description: str = ""
    parents: tuple[str, ...] = ()
    owner: str = "admin"


class RolesResponse(BaseModel):
    """``GET admin/roles``."""

    model_config = API_STRICT

    roles: tuple[RoleBody, ...] = ()


class GroupBody(BaseModel):
    """A group (Entra or local) with its parent roles and owner."""

    model_config = API_STRICT

    id: str
    kind: Literal["entra", "local"]
    name: str = ""
    parents: tuple[str, ...] = ()
    owner: str = "admin"


class GroupsResponse(BaseModel):
    """``GET admin/groups``."""

    model_config = API_STRICT

    groups: tuple[GroupBody, ...] = ()


class PolicyBody(BaseModel):
    """A stored policy."""

    model_config = API_STRICT

    id: str
    text: str
    owner: str
    enabled: bool = True


class PoliciesResponse(BaseModel):
    """``GET admin/policies``."""

    model_config = API_STRICT

    policies: tuple[PolicyBody, ...] = ()


class AppBody(BaseModel):
    """A registered app."""

    model_config = API_STRICT

    name: str
    namespace: str
    manifest_v: int


class AppsResponse(BaseModel):
    """``GET admin/apps``."""

    model_config = API_STRICT

    apps: tuple[AppBody, ...] = ()


class StoredLinkBody(BaseModel):
    """A stored landing link with its owner."""

    model_config = API_STRICT

    id: str
    title: str
    url: str
    icon: str | None = None
    description: str = ""
    roles: tuple[str, ...] = ()
    owner: str = "admin"
    position: int = 0


class LinksResponse(BaseModel):
    """``GET admin/links``."""

    model_config = API_STRICT

    links: tuple[StoredLinkBody, ...] = ()


class DefaultRolesResponse(BaseModel):
    """``GET admin/default-roles``."""

    model_config = API_STRICT

    roles: tuple[str, ...] = ()
    generation: int


class AuditQuery(BaseModel):
    """Query of ``GET admin/audit?since&who&limit``."""

    model_config = API_STRICT

    since: datetime | None = None
    who: str | None = None
    limit: int = Field(default=100, ge=1, le=1000)


class AuditEntryBody(BaseModel):
    """One audit row: who, how, why, the op tags and the outcome."""

    model_config = API_STRICT

    at: datetime
    actor_kind: Literal["cli", "agent", "web"]
    actor_name: str
    via: str | None = None
    reason: str
    ops: tuple[str, ...] = ()
    generation: int | None = None
    outcome: Literal["applied", "rejected", "dry-run", "denied"]


class AuditResponse(BaseModel):
    """``GET admin/audit``: newest first."""

    model_config = API_STRICT

    entries: tuple[AuditEntryBody, ...] = ()


class CheckRequestBody(BaseModel):
    """``POST admin/check``: ``groups`` None = UNKNOWN; ``action`` a Hermes action (``profile.view``)."""

    model_config = API_STRICT

    email: Email
    groups: tuple[str, ...] | None = None
    action: str = Field(min_length=1)
    resource: EntityRefBody
    context: dict[str, str] = Field(default_factory=dict[str, str])


class CheckResponse(BaseModel):
    """The store's answer to a check."""

    model_config = API_STRICT

    allow: bool
    policy_ids: tuple[str, ...] = ()
    generation: int
    errors: tuple[str, ...] = ()


class ImpactEntryBody(BaseModel):
    """One decision a change flips."""

    model_config = API_STRICT

    principal: str
    action: str
    resource: EntityRefBody
    before: bool
    after: bool


class ImpactBody(BaseModel):
    """Decisions gained and lost."""

    model_config = API_STRICT

    gained: tuple[ImpactEntryBody, ...] = ()
    lost: tuple[ImpactEntryBody, ...] = ()
    evaluated: int = 0


class IssueBody(BaseModel):
    """A validation problem or an ownership refusal (``subject`` names the item)."""

    model_config = API_STRICT

    code: str
    message: str
    subject: str | None = None


class PolicyTestBody(BaseModel):
    """The outcome of one manifest policy test."""

    model_config = API_STRICT

    app: str
    name: str
    expect: Literal["allow", "deny"]
    passed: bool


class ChangesPreviewRequest(BaseModel):
    """``POST admin/changes:preview``."""

    model_config = API_STRICT

    ops: tuple[ApiOp, ...] = Field(min_length=1)


class ChangesPreviewResponse(BaseModel):
    """Impact, validation and ownership problems and the generation the preview evaluated."""

    model_config = API_STRICT

    valid: bool
    impact: ImpactBody = Field(default_factory=ImpactBody)
    validation: tuple[IssueBody, ...] = ()
    ownership: tuple[IssueBody, ...] = ()
    tests: tuple[PolicyTestBody, ...] = ()
    generation: int


class ChangesRequest(BaseModel):
    """``POST admin/changes``: applied only when the store is still at ``expected_generation``."""

    model_config = API_STRICT

    ops: tuple[ApiOp, ...] = Field(min_length=1)
    reason: str = Field(min_length=1, max_length=1000, pattern=r"\S")
    expected_generation: int = Field(ge=0)


class ChangesResponse(BaseModel):
    """What ``POST admin/changes`` did."""

    model_config = API_STRICT

    applied: bool
    generation: int | None = None
    published: bool = True
    impact: ImpactBody = Field(default_factory=ImpactBody)
    tests: tuple[PolicyTestBody, ...] = ()


class EntraSyncUser(BaseModel):
    """One user's Entra groups in a bulk sync."""

    model_config = API_STRICT

    email: Email
    display_name: str | None = None
    groups: tuple[EntraGroupBody, ...]


class EntraSyncRequest(BaseModel):
    """``POST admin/sync/entra``."""

    model_config = API_STRICT

    users: tuple[EntraSyncUser, ...]


class EntraSyncResponse(BaseModel):
    """How many users were synced and the new generation (None when nothing changed)."""

    model_config = API_STRICT

    users: int = 0
    generation: int | None = None
