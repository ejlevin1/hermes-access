"""Ownership rule (lane admin implements): ``apply`` runs ``check_ownership`` per op before the op logic.

Rows owned by ``app:<name>`` change only through that app's manifest; ``sync:entra`` memberships only through
``SyncEntraGroups``; an admin override needs ``Actor.override_reason``. A refusal raises ``OwnershipError``.
"""

from __future__ import annotations

from hermes_access_admin.domain.changes import Actor, ChangeOp
from hermes_access_admin.domain.reports import StoreState


def check_ownership(state: StoreState, op: ChangeOp, actor: Actor) -> None:
    """Raise ``OwnershipError(object, owner, op)`` when ``actor`` may not apply ``op`` to ``state``."""
    raise NotImplementedError("ownership checks are not implemented yet")
