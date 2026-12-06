"""Builds Snapshot v1 from a ``StoreState``.

Only enabled policies are published; the schema is the bundled ``Hermes::`` schema merged with every app
fragment; ``roles_index`` and ``group_roles`` are transitive closures; entities are in Cedar JSON; gone
profiles/boards and disabled users are left out.
"""

from __future__ import annotations

import json
from datetime import datetime

from hermes_access_client.domain.errors import ManifestError
from hermes_access_client.domain.hermes_schema import merged_schema
from hermes_access_client.domain.manifest import Manifest
from hermes_access_client.domain.manifest_v2 import manifest_v1_view, parse_any_manifest
from hermes_access_client.domain.refs import GROUP_TYPE, ROLE_TYPE, USER_TYPE, EntityRef
from hermes_access_client.domain.snapshot import AppInfo, CedarEntity, EntityUid, PolicyText, Snapshot
from pydantic import JsonValue

from hermes_access_admin.domain.reports import AppRecord, EntityRecord, StoreState


def _uid(ref: EntityRef) -> EntityUid:
    return EntityUid(type=ref.type, id=ref.id)


def _role_closure(parents: dict[EntityRef, tuple[EntityRef, ...]], start: EntityRef) -> tuple[str, ...]:
    seen: set[EntityRef] = set()
    todo = [start]
    while todo:
        for parent in parents.get(todo.pop(), ()):
            if parent not in seen:
                seen.add(parent)
                todo.append(parent)
    return tuple(sorted(r.id for r in seen if r.type == ROLE_TYPE))


def _cedar_entity(rec: EntityRecord) -> CedarEntity:
    attrs: dict[str, JsonValue] = json.loads(json.dumps(dict(rec.attrs)))
    return CedarEntity(uid=_uid(rec.ref), attrs=attrs, parents=tuple(_uid(p) for p in rec.parents))


def stored_manifest(record: AppRecord) -> Manifest:
    """The manifest of a stored app (raises ``ManifestError`` when the stored text is corrupt)."""
    try:
        return manifest_v1_view(parse_any_manifest(json.loads(record.manifest_json)))
    except ValueError as exc:
        raise ManifestError(f"stored manifest of app {record.name!r} is not valid JSON: {exc}") from exc


def app_schema_fragments(apps: tuple[AppRecord, ...]) -> tuple[str, ...]:
    """The Cedar fragments of the registered apps, in app-name order."""
    return tuple(stored_manifest(a).schema_text for a in apps)


def enabled_policies(state: StoreState) -> tuple[PolicyText, ...]:
    """The policies a snapshot carries (enabled only, in id order)."""
    return tuple(PolicyText(id=p.id, text=p.text) for p in state.policies if p.enabled)


def disabled_users(state: StoreState) -> frozenset[EntityRef]:
    """The users a snapshot leaves out: ``disabled`` ones are denied everywhere."""
    return frozenset(EntityRef(USER_TYPE, u.email) for u in state.users if u.state == "disabled")


def snapshot_entities(state: StoreState) -> tuple[CedarEntity, ...]:
    """Cedar JSON entities of ``state`` without gone inventory items and disabled users."""
    hidden = disabled_users(state)
    return tuple(_cedar_entity(e) for e in state.entities if not e.gone and e.ref not in hidden)


def merged_state_schema(state: StoreState) -> str:
    """The merged Cedar schema text of ``state``."""
    return merged_schema(app_schema_fragments(state.apps))


def build_snapshot(state: StoreState, *, published_at: datetime) -> Snapshot:
    """Snapshot v1 of ``state`` (generation = ``state.generation``)."""
    parents = {e.ref: e.parents for e in state.entities}
    hidden = disabled_users(state)
    users = [e.ref for e in state.entities if e.ref.type == USER_TYPE and e.ref not in hidden]
    groups = [e.ref for e in state.entities if e.ref.type == GROUP_TYPE]
    return Snapshot(
        generation=state.generation,
        published_at=published_at,
        schema=merged_state_schema(state),
        policies=enabled_policies(state),
        entities=snapshot_entities(state),
        roles_index={u.id: _role_closure(parents, u) for u in users},
        group_roles={g.id: _role_closure(parents, g) for g in groups},
        apps=tuple(AppInfo(name=a.name, namespace=a.namespace) for a in state.apps),
    )
