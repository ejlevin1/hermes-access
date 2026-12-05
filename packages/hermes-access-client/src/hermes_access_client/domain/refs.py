"""Hot-path references: entity and action refs in Cedar's ``Type::"id"`` form, plus extra entities."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Union

from typing_extensions import TypeAliasType

from hermes_access_client.domain.errors import HermesAccessError

HERMES_NAMESPACE = "Hermes"
USER_TYPE = "Hermes::User"
GROUP_TYPE = "Hermes::Group"
ROLE_TYPE = "Hermes::Role"
PROFILE_TYPE = "Hermes::Profile"
BOARD_TYPE = "Hermes::Board"

CedarValue = TypeAliasType(
    "CedarValue",
    Union[str, int, bool, Sequence["CedarValue"], Mapping[str, "CedarValue"]],  # noqa: UP007 - runtime alias
)
"""A Cedar attribute value as JSON-compatible data (sets are sequences, records mappings)."""

_UID_RE = re.compile(
    r'^(?P<type>[A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_][A-Za-z0-9_]*)*)::"(?P<id>(?:[^"\\]|\\.)*)"$'
)
_ACTION_SUFFIX = "::Action"


def _unescape(raw: str) -> str:
    return raw.replace('\\"', '"').replace("\\\\", "\\")


def _escape(raw: str) -> str:
    return raw.replace("\\", "\\\\").replace('"', '\\"')


@dataclass(frozen=True, slots=True)
class EntityRef:
    """A Cedar entity uid: ``type`` like ``Hermes::Profile``, ``id`` like ``household``."""

    type: str
    id: str

    @classmethod
    def parse(cls, text: str) -> EntityRef:
        """Parse ``Hermes::Profile::"household"``; raise ``HermesAccessError`` on any other shape."""
        match = _UID_RE.match(text.strip())
        if match is None:
            raise HermesAccessError(f"not a Cedar entity uid: {text!r}")
        return cls(match.group("type"), _unescape(match.group("id")))

    @property
    def namespace(self) -> str:
        """The namespace part of ``type`` (``Hermes`` for ``Hermes::Profile``; empty when unqualified)."""
        head, _, _ = self.type.rpartition("::")
        return head

    def cedar(self) -> str:
        """Render as Cedar surface syntax (``Hermes::Profile::"household"``)."""
        return f'{self.type}::"{_escape(self.id)}"'

    def __str__(self) -> str:
        return self.cedar()


@dataclass(frozen=True, slots=True)
class ActionRef:
    """A Cedar action: ``ActionRef("Hermes", "profile.view")`` is ``Hermes::Action::"profile.view"``."""

    namespace: str
    name: str

    @classmethod
    def parse(cls, text: str) -> ActionRef:
        """Parse ``Hermes::Action::"profile.view"``; raise ``HermesAccessError`` on any other shape."""
        ref = EntityRef.parse(text)
        if not ref.type.endswith(_ACTION_SUFFIX):
            raise HermesAccessError(f"not a namespaced Cedar action: {text!r}")
        return cls(ref.type.removesuffix(_ACTION_SUFFIX), ref.id)

    @property
    def uid(self) -> EntityRef:
        """The action as an entity ref (type ``<namespace>::Action``)."""
        return EntityRef(f"{self.namespace}{_ACTION_SUFFIX}", self.name)

    def cedar(self) -> str:
        """Render as Cedar surface syntax."""
        return self.uid.cedar()

    def __str__(self) -> str:
        return self.cedar()


@dataclass(frozen=True, slots=True, kw_only=True)
class Entity:
    """An entity an app adds to one request (``Request.extra_entities``): only of the app's own namespace."""

    ref: EntityRef
    attrs: Mapping[str, CedarValue] = field(default_factory=dict[str, CedarValue])
    parents: tuple[EntityRef, ...] = ()
