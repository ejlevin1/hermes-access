"""Argument models of the agent tools (pydantic, ``extra="forbid"``): one per tool, parsed at the edge."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from hermes_access_admin.domain.changes import (
    AddPolicy,
    AssignMembership,
    RegisterApp,
    RemoveApp,
    RemoveMembership,
    RemovePolicy,
    SetAttr,
    SetPolicyEnabled,
    UnsetAttr,
)
from hermes_access_client.domain.refs import CedarValue, EntityRef
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

_STRICT = ConfigDict(extra="forbid", frozen=True)

EntityKindName = Literal["user", "group", "role", "profile", "board"]
ShowKind = Literal["user", "group", "role", "profile", "board", "policy", "app"]

AgentOp = Annotated[
    AssignMembership
    | RemoveMembership
    | SetAttr
    | UnsetAttr
    | AddPolicy
    | SetPolicyEnabled
    | RemovePolicy
    | RegisterApp
    | RemoveApp,
    Field(discriminator="op"),
]
OPS_ADAPTER: TypeAdapter[tuple[AgentOp, ...]] = TypeAdapter(tuple[AgentOp, ...])


class EntityArg(BaseModel):
    """An entity named by ``kind`` and ``id`` (``{"kind": "profile", "id": "household"}``)."""

    model_config = _STRICT

    kind: EntityKindName
    id: str = Field(min_length=1)

    def ref(self) -> EntityRef:
        """The Cedar ref (``Hermes::Profile::"household"``)."""
        return EntityRef(f"Hermes::{self.kind.capitalize()}", self.id)


class ShowArgs(BaseModel):
    """``access_show``."""

    model_config = _STRICT

    kind: ShowKind
    id: str = Field(min_length=1)


class ListArgs(BaseModel):
    """``access_list``."""

    model_config = _STRICT

    kind: ShowKind


class CheckArgs(BaseModel):
    """``access_check``: ``groups`` omitted means UNKNOWN (not empty)."""

    model_config = _STRICT

    email: str = Field(min_length=3)
    groups: tuple[str, ...] | None = None
    action: str = Field(description='Cedar uid, e.g. Hermes::Action::"profile.view"')
    resource: str = Field(description='Cedar uid, e.g. Hermes::Profile::"household"')
    context: dict[str, str] = Field(default_factory=dict[str, str])


class AuditArgs(BaseModel):
    """``access_audit``."""

    model_config = _STRICT

    since: datetime | None = None
    who: str | None = None


class ImpactArgs(BaseModel):
    """``access_impact``: ops in ChangeSet JSON form (``{"op": "assign_membership", ...}``)."""

    model_config = _STRICT

    ops: tuple[dict[str, object], ...] = Field(min_length=1)


class WriteArgs(BaseModel):
    """Fields every write shares: a non-empty ``reason`` and ``dry_run`` (default true)."""

    model_config = _STRICT

    reason: str = Field(min_length=1, pattern=r"\S", description="Why; recorded in the audit log.")
    dry_run: bool = Field(default=True, description="true: report impact and tests only; false: apply.")


class MembershipArgs(WriteArgs):
    """``access_assign`` / ``access_remove``."""

    member: EntityArg
    parent: EntityArg


class SetAttrArgs(WriteArgs):
    """``access_set_attr`` (``unset: true`` removes the attribute)."""

    entity: EntityArg
    name: str = Field(min_length=1)
    value: CedarValue | None = None
    unset: bool = False


class PolicyAddArgs(WriteArgs):
    """``access_policy_add``."""

    id: str = Field(min_length=1)
    text: str = Field(min_length=1, description="One Cedar policy statement.")
    owner: str = "admin"


class PolicyIdArgs(WriteArgs):
    """``access_policy_enable`` / ``_disable`` / ``_remove``."""

    id: str = Field(min_length=1)


class AppRegisterArgs(WriteArgs):
    """``access_app_register``: ``manifest`` is Manifest v1 as JSON."""

    manifest: dict[str, object]
