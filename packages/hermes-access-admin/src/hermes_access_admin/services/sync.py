"""Inventory sync: profiles/boards on disk vs the store, as a ``ChangeSet``.

Entities that vanish are marked gone (attrs are kept, so a profile that returns keeps its settings); new ones
are created with the schema defaults; ones that return are revived.
"""

from __future__ import annotations

from hermes_access_client.domain.refs import BOARD_TYPE, PROFILE_TYPE, EntityRef

from hermes_access_admin.domain.changes import ChangeOp, ChangeSet, MarkGone, UpsertEntity
from hermes_access_admin.domain.reports import InventoryItem, StoreState, SyncReport

_INVENTORY_TYPES = (PROFILE_TYPE, BOARD_TYPE)


def plan_sync(state: StoreState, found: tuple[InventoryItem, ...]) -> ChangeSet:
    """Upsert new profiles/boards, revive returning ones (stored attrs kept), mark vanished ones gone."""
    stored = {e.ref: e for e in state.entities if e.ref.type in _INVENTORY_TYPES}
    seen = {item.ref for item in found}
    ops: list[ChangeOp] = []
    for item in sorted(found, key=lambda i: (i.ref.type, i.ref.id)):
        record = stored.get(item.ref)
        if record is None:
            ops.append(UpsertEntity(entity=item.ref, attrs=dict(item.attrs)))
        elif record.gone:
            ops.append(MarkGone(entity=item.ref, gone=False))
    ops.extend(
        MarkGone(entity=ref)
        for ref, rec in sorted(stored.items(), key=_key)
        if ref not in seen and not rec.gone
    )
    return ChangeSet(ops=tuple(ops))


def _key(pair: tuple[EntityRef, object]) -> tuple[str, str]:
    return (pair[0].type, pair[0].id)


def report_for(plan: ChangeSet, found: tuple[InventoryItem, ...], generation: int | None) -> SyncReport:
    """What ``plan`` does, as a ``SyncReport`` (``generation`` is the one it produced, None if no write)."""
    added = tuple(op.entity for op in plan.ops if isinstance(op, UpsertEntity))
    removed = tuple(op.entity for op in plan.ops if isinstance(op, MarkGone) and op.gone)
    revived = sum(1 for op in plan.ops if isinstance(op, MarkGone) and not op.gone)
    unchanged = len(found) - len(added) - revived
    return SyncReport(added=added, removed=removed, unchanged=unchanged, generation=generation)
