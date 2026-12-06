"""Store v2 user ops on a ``WorkingState`` (lane admin implements; the contract fixes the signatures).

``provision_user``: create or activate the user (``invited`` -> ``active``), record name and first_seen,
and on the first activation assign the Default roles once (``defaults_applied_at``). ``set_user_state``:
existing users only. ``set_default_roles``: every id must name a role. ``apply_default_roles_to_all``:
admin-owned memberships for every user. ``register_app_roles``: a v2 manifest's roles
(owner ``app:<name>``).
"""

from __future__ import annotations

from hermes_access_client.domain.manifest_v2 import ManifestV2

from hermes_access_admin.domain.changes import (
    ApplyDefaultRolesToAll,
    ProvisionUser,
    SetDefaultRoles,
    SetUserState,
)
from hermes_access_admin.services.working import WorkingState

_TODO = "store v2 user ops are not implemented yet"


def provision_user(work: WorkingState, op: ProvisionUser) -> None:
    """Create or activate ``op.email`` (Default roles once, on first activation)."""
    raise NotImplementedError(_TODO)


def set_user_state(work: WorkingState, op: SetUserState) -> None:
    """Set an existing user's state; ``NotFoundError`` when the user is unknown."""
    raise NotImplementedError(_TODO)


def set_default_roles(work: WorkingState, op: SetDefaultRoles) -> None:
    """Replace the Default roles; ``NotFoundError`` for an unknown role id."""
    raise NotImplementedError(_TODO)


def apply_default_roles_to_all(work: WorkingState, op: ApplyDefaultRolesToAll) -> None:
    """Assign the Default roles to every user (existing edges keep their owner)."""
    raise NotImplementedError(_TODO)


def register_app_roles(work: WorkingState, manifest: ManifestV2) -> None:
    """Create or update the roles a v2 manifest declares (owner ``app:<name>``) and its launcher link."""
    raise NotImplementedError(_TODO)
