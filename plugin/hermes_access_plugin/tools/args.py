"""Argument models of the users/links/defaults/grant tools (pydantic, ``extra="forbid"``)."""

from __future__ import annotations

from typing import Literal

from hermes_access_client.domain.refs import EntityRef
from pydantic import BaseModel, ConfigDict, Field

from ..models import EntityArg, WriteArgs  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only

_STRICT = ConfigDict(extra="forbid", frozen=True)


class OptionalEmailArgs(BaseModel):
    """``access_users`` / ``access_links``: one user's view (or the links that user sees), or all."""

    model_config = _STRICT

    email: str | None = Field(default=None, min_length=1)


class NoArgs(BaseModel):
    """``access_default_roles``."""

    model_config = _STRICT


class PrincipalArg(BaseModel):
    """A user (id = email), group or role."""

    model_config = _STRICT

    kind: Literal["user", "group", "role"]
    id: str = Field(min_length=1)

    def ref(self) -> EntityRef:
        """The Cedar ref (users are keyed by lower-case email)."""
        return EntityRef(
            f"Hermes::{self.kind.capitalize()}", self.id.lower() if self.kind == "user" else self.id
        )


class GrantArgs(WriteArgs):
    """``access_grant``: one permit/forbid statement. ``resource`` omitted = any of ``resource_type``."""

    principal: PrincipalArg
    action: str = Field(min_length=1, description="Hermes action, e.g. profile.view.")
    resource_type: Literal["Hermes::Profile", "Hermes::Board"]
    resource: EntityArg | None = None
    effect: Literal["permit", "forbid"] = "permit"
    id: str | None = Field(default=None, min_length=1, description="Policy id (default grant-<hash>).")


class LinkUpsertArgs(WriteArgs):
    """``access_link_upsert``: ``roles`` empty = visible to everyone."""

    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    url: str = Field(min_length=1)
    icon: str | None = None
    description: str = ""
    roles: tuple[str, ...] = ()
    position: int = 0


class LinkRemoveArgs(WriteArgs):
    """``access_link_remove``."""

    id: str = Field(min_length=1)


class UserStateArgs(WriteArgs):
    """``access_user_state``."""

    email: str = Field(min_length=1)
    state: Literal["invited", "active", "disabled"]


class DefaultRolesSetArgs(WriteArgs):
    """``access_default_roles_set``: replaces the list (empty clears it)."""

    roles: tuple[str, ...]
