"""Value records of store schema v2: owners, user info, landing links and Entra groups (frozen dataclasses).

Owners (binding): ``admin`` (the default of every row), ``app:<name>`` (rows an app's manifest created) and
``sync:entra`` (memberships the Entra sync created; never entities).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal, TypeAlias

from hermes_access_client.domain.refs import EntityRef

UserState: TypeAlias = Literal["invited", "active", "disabled"]
"""``invited`` (provisioned by an admin, never seen), ``active`` (may sign in), ``disabled`` (refused)."""

OWNER_ADMIN: Final = "admin"
OWNER_APP_PREFIX: Final = "app:"
OWNER_SYNC_ENTRA: Final = "sync:entra"


def app_owner(app: str) -> str:
    """The owner string of rows created by app ``app`` (``app:<name>``)."""
    return f"{OWNER_APP_PREFIX}{app}"


@dataclass(frozen=True, slots=True, kw_only=True)
class EntraGroup:
    """An Entra ID group as the portal reports it: object id and display name."""

    id: str
    name: str


@dataclass(frozen=True, slots=True, kw_only=True)
class LinkRecord:
    """A landing link shown to users holding any of ``roles`` (no roles = everyone active)."""

    id: str
    title: str
    url: str
    icon: str | None = None
    description: str = ""
    roles: tuple[str, ...] = ()
    owner: str = OWNER_ADMIN
    position: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class UserInfo:
    """Per-user facts of store v2 beyond the Cedar entity (users are keyed by lower-case email)."""

    email: str
    state: UserState = "active"
    name: str | None = None
    first_seen: datetime | None = None
    last_seen: datetime | None = None
    defaults_applied_at: datetime | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class EntityOwner:
    """The owner of one user, group or role row."""

    ref: EntityRef
    owner: str


@dataclass(frozen=True, slots=True, kw_only=True)
class MembershipOwner:
    """The owner of one ``member`` -> ``parent`` edge."""

    member: EntityRef
    parent: EntityRef
    owner: str
