"""Snapshot v1: the published, read-only view every client decides against (written only by the admin)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue

from hermes_access_client.domain.errors import SnapshotError
from hermes_access_client.domain.refs import EntityRef
from hermes_access_client.domain.versioned import parse_versioned, parse_versioned_json

SNAPSHOT_VERSION = 1

_STRICT = ConfigDict(frozen=True, extra="forbid", populate_by_name=True, serialize_by_alias=True)


class PolicyText(BaseModel):
    """One Cedar policy statement with its stable id (exactly one ``permit``/``forbid`` per text)."""

    model_config = _STRICT

    id: str = Field(min_length=1)
    text: str = Field(min_length=1)


class EntityUid(BaseModel):
    """Cedar JSON entity uid ``{"type": "Hermes::Profile", "id": "household"}``."""

    model_config = _STRICT

    type: str = Field(min_length=1)
    id: str

    def ref(self) -> EntityRef:
        """As a hot-path ``EntityRef``."""
        return EntityRef(self.type, self.id)


class CedarEntity(BaseModel):
    """One entity in Cedar's JSON entity format: ``{uid, attrs, parents}``."""

    model_config = _STRICT

    uid: EntityUid
    attrs: dict[str, JsonValue] = Field(default_factory=dict[str, JsonValue])
    parents: tuple[EntityUid, ...] = ()


class AppInfo(BaseModel):
    """A registered app and its Cedar namespace (``example-app`` / ``ExampleApp``)."""

    model_config = _STRICT

    name: str = Field(min_length=1)
    namespace: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")


class Snapshot(BaseModel):
    """Snapshot v1 (``extra="forbid"``).

    ``schema`` is the merged Cedar schema text (``Hermes::`` plus every app fragment); ``policies`` are the
    enabled policies only; ``roles_index`` maps each user email to the transitive closure of its roles;
    ``group_roles`` maps each group id to the closure of its roles (used by ``roles_of`` without Cedar).
    """

    model_config = _STRICT

    v: Literal[1] = 1
    generation: int = Field(ge=0)
    published_at: AwareDatetime
    schema_text: str = Field(alias="schema")
    policies: tuple[PolicyText, ...] = ()
    entities: tuple[CedarEntity, ...] = ()
    roles_index: dict[str, tuple[str, ...]] = Field(default_factory=dict[str, tuple[str, ...]])
    group_roles: dict[str, tuple[str, ...]] = Field(default_factory=dict[str, tuple[str, ...]])
    apps: tuple[AppInfo, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class LoadedSnapshot:
    """A snapshot as returned by a ``SnapshotSource``: the model plus when and from what kind it was
    loaded."""

    snapshot: Snapshot
    loaded_at: float
    source_kind: str


def parse_snapshot(raw: object) -> Snapshot:
    """Validate decoded JSON as Snapshot v1; newer ``v`` or any invalid field raises ``SnapshotError``."""
    return parse_versioned(raw, Snapshot, supported=SNAPSHOT_VERSION, error=SnapshotError, what="snapshot")


def parse_snapshot_json(text: str | bytes) -> Snapshot:
    """Validate JSON text as Snapshot v1; raises ``SnapshotError``."""
    return parse_versioned_json(
        text, Snapshot, supported=SNAPSHOT_VERSION, error=SnapshotError, what="snapshot"
    )
