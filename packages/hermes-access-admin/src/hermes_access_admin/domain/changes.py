"""``ChangeSet``: the only way to change the store. Every op is a frozen dataclass with an ``op`` tag, so a
``ChangeSet`` round-trips through JSON (``pydantic.TypeAdapter(ChangeSet)``) for the CLI and the plugin."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal, TypeAlias

from hermes_access_client.domain.manifest import Manifest
from hermes_access_client.domain.manifest_v2 import ManifestV2
from hermes_access_client.domain.refs import CedarValue, EntityRef
from pydantic import Field

from hermes_access_admin.domain.records import EntraGroup, LinkRecord, UserState


@dataclass(frozen=True, slots=True, kw_only=True)
class AssignMembership:
    """Make ``member`` a child of ``parent`` (User in Group/Role, Group in Role, Role in Role). No cycles."""

    op: Literal["assign_membership"] = "assign_membership"
    member: EntityRef
    parent: EntityRef


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveMembership:
    """Remove the ``member`` -> ``parent`` edge (no-op error if absent: ``NotFoundError``)."""

    op: Literal["remove_membership"] = "remove_membership"
    member: EntityRef
    parent: EntityRef


@dataclass(frozen=True, slots=True, kw_only=True)
class SetAttr:
    """Set attribute ``name`` of ``entity`` (validated against the merged schema)."""

    op: Literal["set_attr"] = "set_attr"
    entity: EntityRef
    name: str
    value: CedarValue


@dataclass(frozen=True, slots=True, kw_only=True)
class UnsetAttr:
    """Remove optional attribute ``name`` of ``entity``."""

    op: Literal["unset_attr"] = "unset_attr"
    entity: EntityRef
    name: str


@dataclass(frozen=True, slots=True, kw_only=True)
class UpsertEntity:
    """Create or replace an entity's attributes (``sync`` uses it for profiles and boards; users, groups,
    roles
    are created this way too). Parents are managed only by membership ops."""

    op: Literal["upsert_entity"] = "upsert_entity"
    entity: EntityRef
    attrs: dict[str, CedarValue]


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveEntity:
    """Delete an entity and every membership edge that mentions it."""

    op: Literal["remove_entity"] = "remove_entity"
    entity: EntityRef


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkGone:
    """Mark an inventoried profile/board as gone from (or back in) the Hermes home; attrs are kept."""

    op: Literal["mark_gone"] = "mark_gone"
    entity: EntityRef
    gone: bool = True


@dataclass(frozen=True, slots=True, kw_only=True)
class AddPolicy:
    """Add a policy (one Cedar statement). ``owner`` is ``admin`` or the app that registered it."""

    op: Literal["add_policy"] = "add_policy"
    id: str
    text: str
    owner: str


@dataclass(frozen=True, slots=True, kw_only=True)
class SetPolicyEnabled:
    """Enable or disable a policy (disabled policies are kept but never published)."""

    op: Literal["set_policy_enabled"] = "set_policy_enabled"
    id: str
    enabled: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class RemovePolicy:
    """Delete a policy."""

    op: Literal["remove_policy"] = "remove_policy"
    id: str


@dataclass(frozen=True, slots=True, kw_only=True)
class RegisterApp:
    """Register or update an app from its manifest (schema fragment, default policies, tests; v2 also
    declares roles, created as ``app:<name>``-owned, and a launcher link)."""

    op: Literal["register_app"] = "register_app"
    manifest: Manifest | ManifestV2


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveApp:
    """Unregister an app and remove the policies it owns."""

    op: Literal["remove_app"] = "remove_app"
    name: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ProvisionUser:
    """Create (or activate an invited) user with ``state``; Default roles are applied once, on first
    activation. ``at`` None: the service stamps its clock time before applying."""

    op: Literal["provision_user"] = "provision_user"
    email: str
    name: str | None = None
    state: Literal["active", "invited"] = "active"
    at: datetime | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SetUserState:
    """Set an existing user's state (``disabled`` refuses every request of that user)."""

    op: Literal["set_user_state"] = "set_user_state"
    email: str
    state: UserState


@dataclass(frozen=True, slots=True, kw_only=True)
class SetDefaultRoles:
    """Replace the Default roles (role ids) new users get on first activation."""

    op: Literal["set_default_roles"] = "set_default_roles"
    roles: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class ApplyDefaultRolesToAll:
    """Assign the current Default roles to every existing user (admin-owned memberships)."""

    op: Literal["apply_default_roles_to_all"] = "apply_default_roles_to_all"


GrantResourceType: TypeAlias = Literal["Hermes::Profile", "Hermes::Board"]


@dataclass(frozen=True, slots=True, kw_only=True)
class GrantPolicy:
    """A policy from the portal's grant form: ``effect`` ``principal`` (User, Group or Role) to do Hermes
    ``action`` (``profile.view``) on ``resource`` (None = any ``resource_type``). ``id`` None: generated."""

    op: Literal["grant_policy"] = "grant_policy"
    id: str | None = None
    effect: Literal["permit", "forbid"] = "permit"
    principal: EntityRef
    action: str
    resource: EntityRef | None = None
    resource_type: GrantResourceType


@dataclass(frozen=True, slots=True, kw_only=True)
class UpsertLink:
    """Create or replace a landing link (by ``link.id``)."""

    op: Literal["upsert_link"] = "upsert_link"
    link: LinkRecord


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveLink:
    """Delete a landing link."""

    op: Literal["remove_link"] = "remove_link"
    id: str


@dataclass(frozen=True, slots=True, kw_only=True)
class SyncEntraGroups:
    """Make ``email``'s ``sync:entra``-owned group memberships exactly ``groups`` (other owners untouched)."""

    op: Literal["sync_entra_groups"] = "sync_entra_groups"
    email: str
    groups: tuple[EntraGroup, ...]


ChangeOp: TypeAlias = Annotated[
    AssignMembership
    | RemoveMembership
    | SetAttr
    | UnsetAttr
    | UpsertEntity
    | RemoveEntity
    | MarkGone
    | AddPolicy
    | SetPolicyEnabled
    | RemovePolicy
    | RegisterApp
    | RemoveApp
    | ProvisionUser
    | SetUserState
    | SetDefaultRoles
    | ApplyDefaultRolesToAll
    | GrantPolicy
    | UpsertLink
    | RemoveLink
    | SyncEntraGroups,
    Field(discriminator="op"),
]


@dataclass(frozen=True, slots=True)
class ChangeSet:
    """An ordered batch of ops applied atomically (all or nothing) as one generation."""

    ops: tuple[ChangeOp, ...]


ActorKind: TypeAlias = Literal["cli", "agent", "web"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Actor:
    """Who made a change: a CLI user, an agent (``session_id`` set) or a web user (``name`` = the verified
    email, ``via`` = ``portal``). ``override_reason`` is set when an admin overrides another owner's row."""

    kind: ActorKind
    name: str
    session_id: str | None = None
    via: str | None = None
    override_reason: str | None = None
