"""``AccessClient``: the read-only API apps embed (stub; the client lane implements it).

Semantics (binding):

- ``roles_of(email, groups)`` = ``roles_index[email]`` union ``group_roles[g]`` for each verified group; no
  Cedar. ``groups=None`` (UNKNOWN) adds no group roles.
- ``is_authorized(req)``: the context always carries ``app`` (forced to this client's app) and ``client`` (the
  calling surface from ``req.context``, e.g. ``web``; ``unknown`` when absent),
  rejects extra entities outside the app's namespace or of type ``Hermes::User`` (``ForbiddenEntityError``),
  denies with reason ``groups-unknown`` when ``groups`` is None and an enabled forbid mentions
  ``Hermes::Group``,
  else asks the engine. No snapshot = deny.
- ``allowed(email, groups, action, resource_type)``: ids of every resource of that type the user may act on;
  memoized per user + groups + generation.
"""

from __future__ import annotations

from collections.abc import Iterable

from hermes_access_client.domain.decision import Decision, Health, Request
from hermes_access_client.domain.refs import ActionRef
from hermes_access_client.ports import Clock, PolicyEngine, SnapshotSource

_LANE = "client lane"


class AccessClient:
    """Read-only access decisions for one app over the published snapshot."""

    def __init__(self, *, app: str, source: SnapshotSource, engine: PolicyEngine, clock: Clock) -> None:
        self._app = app
        self._source = source
        self._engine = engine
        self._clock = clock

    def roles_of(self, email: str, groups: Iterable[str] | None) -> frozenset[str]:
        """The closure of the user's roles (direct + via verified groups); no Cedar evaluation."""
        raise NotImplementedError(_LANE)

    def has_role(self, email: str, groups: Iterable[str] | None, role: str) -> bool:
        """``role in roles_of(email, groups)``."""
        raise NotImplementedError(_LANE)

    def is_authorized(self, req: Request) -> Decision:
        """Decide one request (deny by default, forbid beats permit)."""
        raise NotImplementedError(_LANE)

    def allowed(
        self, email: str, groups: Iterable[str] | None, action: ActionRef, resource_type: str
    ) -> frozenset[str]:
        """Ids of every ``resource_type`` entity ``action`` is allowed on (memoized per user + generation)."""
        raise NotImplementedError(_LANE)

    @property
    def generation(self) -> int | None:
        """The generation of the active snapshot (None before the first one)."""
        raise NotImplementedError(_LANE)

    def health(self) -> Health:
        """Snapshot generation, age, last error and source kind."""
        raise NotImplementedError(_LANE)
