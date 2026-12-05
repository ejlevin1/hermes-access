"""Role lookups from the snapshot's ``roles_index`` and ``group_roles`` (no Cedar; stub)."""

from __future__ import annotations

from collections.abc import Iterable

from hermes_access_client.domain.snapshot import Snapshot


def roles_of(snapshot: Snapshot, email: str, groups: Iterable[str] | None) -> frozenset[str]:
    """``roles_index[lower(email)]`` union ``group_roles[g]`` for each g in ``groups`` (None adds nothing)."""
    raise NotImplementedError("client lane")
