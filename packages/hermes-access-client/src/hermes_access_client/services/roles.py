"""Role lookups from the snapshot's ``roles_index`` and ``group_roles`` (no Cedar)."""

from __future__ import annotations

from collections.abc import Iterable

from hermes_access_client.domain.snapshot import Snapshot


def roles_of(snapshot: Snapshot, email: str, groups: Iterable[str] | None) -> frozenset[str]:
    """``roles_index[lower(email)]`` union ``group_roles[g]`` for each g in ``groups`` (None adds nothing).

    A group the snapshot does not know adds no role.
    """
    found = set(snapshot.roles_index.get(email.strip().lower(), ()))
    if groups is not None:
        by_group = snapshot.group_roles
        for group in groups:
            found.update(by_group.get(group, ()))
    return frozenset(found)
