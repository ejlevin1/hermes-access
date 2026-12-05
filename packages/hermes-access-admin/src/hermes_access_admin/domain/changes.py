"""``ChangeSet``: the only way to change the store. Every op is a frozen dataclass with an ``op`` tag, so a
``ChangeSet`` round-trips through JSON (``pydantic.TypeAdapter(ChangeSet)``) for the CLI and the plugin."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Literal, TypeAlias

from hermes_access_client.domain.manifest import Manifest
from hermes_access_client.domain.refs import CedarValue, EntityRef
from pydantic import Field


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
    """Register or update an app from its manifest (schema fragment, default policies, tests)."""

    op: Literal["register_app"] = "register_app"
    manifest: Manifest


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveApp:
    """Unregister an app and remove the policies it owns."""

    op: Literal["remove_app"] = "remove_app"
    name: str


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
    | RemoveApp,
    Field(discriminator="op"),
]


@dataclass(frozen=True, slots=True)
class ChangeSet:
    """An ordered batch of ops applied atomically (all or nothing) as one generation."""

    ops: tuple[ChangeOp, ...]


ActorKind: TypeAlias = Literal["cli", "agent"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Actor:
    """Who made a change: a CLI user or an agent (``session_id`` set for agents)."""

    kind: ActorKind
    name: str
    session_id: str | None = None
