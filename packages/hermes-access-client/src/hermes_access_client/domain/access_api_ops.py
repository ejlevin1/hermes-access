"""Change ops of the ``/access/v1`` API (pydantic, ``extra="forbid"``, tagged by ``op``).

Exactly the ops the API allows; the plugin maps each to the admin ``ChangeOp`` of the same ``op`` tag. Any
other ``op`` fails validation (the route answers 422 ``op_not_allowed``).
"""

from __future__ import annotations

from typing import Annotated, Final, Literal, TypeAlias

from pydantic import BaseModel, ConfigDict, Field

API_STRICT: Final = ConfigDict(frozen=True, extra="forbid")

EntityTypeName: TypeAlias = Literal[
    "Hermes::User", "Hermes::Group", "Hermes::Role", "Hermes::Profile", "Hermes::Board"
]
AttrValue: TypeAlias = str | int | bool | list[str]
"""Attribute values the API accepts for groups and roles."""

API_OP_TAGS: Final = (
    "assign_membership",
    "remove_membership",
    "upsert_entity",
    "remove_entity",
    "set_policy_enabled",
    "remove_policy",
    "grant_policy",
    "provision_user",
    "set_user_state",
    "set_default_roles",
    "apply_default_roles_to_all",
    "upsert_link",
    "remove_link",
)
"""The ``op`` tags allowed through the API."""


class EntityRefBody(BaseModel):
    """A ``Hermes::`` entity: type and id (users by email)."""

    model_config = API_STRICT

    type: EntityTypeName
    id: str = Field(min_length=1, max_length=320)


class AssignMembershipOp(BaseModel):
    """Make ``member`` a child of ``parent``."""

    model_config = API_STRICT

    op: Literal["assign_membership"] = "assign_membership"
    member: EntityRefBody
    parent: EntityRefBody


class RemoveMembershipOp(BaseModel):
    """Remove the ``member`` -> ``parent`` edge."""

    model_config = API_STRICT

    op: Literal["remove_membership"] = "remove_membership"
    member: EntityRefBody
    parent: EntityRefBody


class UpsertEntityOp(BaseModel):
    """Create or replace a group or role."""

    model_config = API_STRICT

    op: Literal["upsert_entity"] = "upsert_entity"
    entity: EntityRefBody
    attrs: dict[str, AttrValue] = Field(default_factory=dict[str, AttrValue])


class RemoveEntityOp(BaseModel):
    """Delete an entity and its membership edges."""

    model_config = API_STRICT

    op: Literal["remove_entity"] = "remove_entity"
    entity: EntityRefBody


class SetPolicyEnabledOp(BaseModel):
    """Enable or disable a policy."""

    model_config = API_STRICT

    op: Literal["set_policy_enabled"] = "set_policy_enabled"
    id: str = Field(min_length=1)
    enabled: bool


class RemovePolicyOp(BaseModel):
    """Delete a policy."""

    model_config = API_STRICT

    op: Literal["remove_policy"] = "remove_policy"
    id: str = Field(min_length=1)


class GrantPolicyOp(BaseModel):
    """A grant from the form: ``effect`` ``principal`` ``action`` on ``resource`` (None = any of
    ``resource_type``)."""

    model_config = API_STRICT

    op: Literal["grant_policy"] = "grant_policy"
    id: str | None = None
    effect: Literal["permit", "forbid"] = "permit"
    principal: EntityRefBody
    action: str = Field(min_length=1)
    resource: EntityRefBody | None = None
    resource_type: Literal["Hermes::Profile", "Hermes::Board"]


class ProvisionUserOp(BaseModel):
    """Invite a user (the API only invites; activation happens on the user's first visit)."""

    model_config = API_STRICT

    op: Literal["provision_user"] = "provision_user"
    email: str = Field(min_length=3, max_length=320)
    name: str | None = None
    state: Literal["invited"] = "invited"


class SetUserStateOp(BaseModel):
    """Set a user's state."""

    model_config = API_STRICT

    op: Literal["set_user_state"] = "set_user_state"
    email: str = Field(min_length=3, max_length=320)
    state: Literal["invited", "active", "disabled"]


class SetDefaultRolesOp(BaseModel):
    """Replace the Default roles."""

    model_config = API_STRICT

    op: Literal["set_default_roles"] = "set_default_roles"
    roles: tuple[str, ...]


class ApplyDefaultRolesToAllOp(BaseModel):
    """Assign the Default roles to every existing user."""

    model_config = API_STRICT

    op: Literal["apply_default_roles_to_all"] = "apply_default_roles_to_all"


class LinkBody(BaseModel):
    """A landing link as written through the API (the store sets ``owner``)."""

    model_config = API_STRICT

    id: str = Field(min_length=1, max_length=128)
    title: str = Field(min_length=1, max_length=200)
    url: str = Field(pattern=r"^(https?://|/)\S*$", max_length=2048)
    icon: str | None = None
    description: str = ""
    roles: tuple[str, ...] = ()
    position: int = 0


class UpsertLinkOp(BaseModel):
    """Create or replace a landing link."""

    model_config = API_STRICT

    op: Literal["upsert_link"] = "upsert_link"
    link: LinkBody


class RemoveLinkOp(BaseModel):
    """Delete a landing link."""

    model_config = API_STRICT

    op: Literal["remove_link"] = "remove_link"
    id: str = Field(min_length=1)


ApiOp: TypeAlias = Annotated[
    AssignMembershipOp
    | RemoveMembershipOp
    | UpsertEntityOp
    | RemoveEntityOp
    | SetPolicyEnabledOp
    | RemovePolicyOp
    | GrantPolicyOp
    | ProvisionUserOp
    | SetUserStateOp
    | SetDefaultRolesOp
    | ApplyDefaultRolesToAllOp
    | UpsertLinkOp
    | RemoveLinkOp,
    Field(discriminator="op"),
]
