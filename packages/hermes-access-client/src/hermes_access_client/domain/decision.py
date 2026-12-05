"""Hot-path request/decision types of the client (frozen slots dataclasses, built per check)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from hermes_access_client.domain.refs import ActionRef, Entity, EntityRef

REASON_GROUPS_UNKNOWN = "groups-unknown"
"""``Decision.reasons`` entry when groups were UNKNOWN and an enabled forbid mentions ``Hermes::Group``."""

CONTEXT_CLIENT = "client"
CONTEXT_APP = "app"


@dataclass(frozen=True, slots=True, kw_only=True)
class Request:
    """One authorization question.

    ``principal`` is the user's email (the client lower-cases it into the ``Hermes::User`` id). ``groups`` are
    the verified group ids of the user (Entra GUIDs, ``local:<name>``); ``None`` means UNKNOWN: the request is
    evaluated without group parents and denied (reason ``groups-unknown``) if any enabled forbid mentions
    ``Hermes::Group``. ``context`` always ends up carrying ``client`` and ``app`` (the client fills ``app``).
    ``extra_entities`` may only be of the calling app's namespace and never ``Hermes::User``, else
    ``ForbiddenEntityError``.
    """

    principal: str
    groups: frozenset[str] | None
    action: ActionRef
    resource: EntityRef
    context: Mapping[str, str] = field(default_factory=dict[str, str])
    extra_entities: tuple[Entity, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Decision:
    """The answer to a ``Request``. Deny by default: ``allow`` is True only if a permit matched and no forbid
    did.

    ``reasons`` are the ids of the deciding policies (the matched forbids on deny, the matched permits on
    allow; empty on default deny) or a synthetic reason such as ``groups-unknown``. ``errors`` are evaluation
    diagnostics (an erroring policy never allows). ``generation`` is the snapshot generation decided against.
    """

    allow: bool
    reasons: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    generation: int = -1


@dataclass(frozen=True, slots=True, kw_only=True)
class Health:
    """Client health: snapshot ``generation`` (None before the first load), its ``age_s`` since publish,
    the ``last_error`` of a failed reload (the last good snapshot stays active) and the ``source_kind``."""

    generation: int | None
    age_s: float | None
    last_error: str | None
    source_kind: str


@dataclass(frozen=True, slots=True, kw_only=True)
class GroupLookup:
    """Result of resolving a user's groups: ``ok`` with ``groups``, or unknown (``ok`` False) with
    ``error``."""

    ok: bool
    groups: frozenset[str] = frozenset()
    error: str | None = None

    @classmethod
    def known(cls, groups: frozenset[str]) -> GroupLookup:
        """The groups were resolved from verified identity."""
        return cls(ok=True, groups=groups)

    @classmethod
    def unknown(cls, error: str) -> GroupLookup:
        """The groups could not be resolved; callers pass ``groups=None`` (UNKNOWN) on."""
        return cls(ok=False, error=error)

    @property
    def groups_or_unknown(self) -> frozenset[str] | None:
        """The value for ``Request.groups``: the groups when known, else ``None``."""
        return self.groups if self.ok else None
