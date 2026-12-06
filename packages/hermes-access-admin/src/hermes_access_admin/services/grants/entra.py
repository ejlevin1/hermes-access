"""``SyncEntraGroups``: replace a user's ``sync:entra`` memberships (lane grants implements)."""

from __future__ import annotations

from hermes_access_admin.domain.changes import SyncEntraGroups
from hermes_access_admin.services.working import WorkingState


def sync_entra_groups(work: WorkingState, op: SyncEntraGroups) -> None:
    """Make the user's ``sync:entra`` group edges exactly ``op.groups`` (other owners untouched)."""
    raise NotImplementedError("the Entra group sync is not implemented yet")
