"""``AccessClient``: the read-only API apps embed.

Semantics:

- every check calls ``SnapshotSource.current()`` first (revocation = the next check) and recompiles when the
  generation changed; a generation that does not compile denies everything (fail closed).
- ``roles_of(email, groups)`` = ``roles_index[email]`` union ``group_roles[g]`` for each verified group; no
  Cedar. ``groups=None`` (UNKNOWN) adds no group roles.
- ``is_authorized(req)``: the context always carries ``app`` (forced to this client's app) and ``client`` (the
  calling surface from ``req.context``, e.g. ``web``; ``unknown`` when absent); extra entities outside the
  app's namespace (or parented outside it) raise ``ForbiddenEntityError``; an unknown principal is denied;
  ``groups=None`` is denied with reason ``groups-unknown`` when an enabled forbid mentions ``Hermes::Group``;
  else the engine decides. No snapshot = deny.
- ``allowed(email, groups, action, resource_type)``: ids of every resource of that type the user may act on,
  decided in one batch with context ``client=unknown``; memoised per generation + user + groups + action +
  type.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from collections.abc import Hashable, Iterable
from dataclasses import dataclass, replace

from hermes_access_client.domain.decision import (
    CONTEXT_APP,
    CONTEXT_CLIENT,
    REASON_GROUPS_UNKNOWN,
    Decision,
    Health,
    Request,
)
from hermes_access_client.domain.engine import CompiledPolicies
from hermes_access_client.domain.errors import ForbiddenEntityError, PolicyCompileError
from hermes_access_client.domain.ids import user_id
from hermes_access_client.domain.refs import (
    GROUP_TYPE,
    HERMES_NAMESPACE,
    USER_TYPE,
    ActionRef,
    Entity,
    EntityRef,
)
from hermes_access_client.domain.snapshot import LoadedSnapshot
from hermes_access_client.ports import Clock, PolicyEngine, SnapshotSource
from hermes_access_client.services import roles
from hermes_access_client.services.decision_cache import AllowedMemo, CacheKey, DecisionCache, DecisionKey

log = logging.getLogger(__name__)

REASON_UNKNOWN_PRINCIPAL = "unknown-principal"
REASON_NO_SNAPSHOT = "no-snapshot"
CLIENT_UNKNOWN = "unknown"

_FORBID = re.compile(r"\bforbid\b")


@dataclass(frozen=True, slots=True, kw_only=True)
class _Active:
    """One compiled generation plus the facts the checks need, derived once."""

    loaded: LoadedSnapshot
    generation: int
    compiled: CompiledPolicies | None
    users: frozenset[str]
    group_forbid: bool
    app_namespace: str | None


def _mentions_group_forbid(loaded: LoadedSnapshot) -> bool:
    return any(_FORBID.search(p.text) and GROUP_TYPE in p.text for p in loaded.snapshot.policies)


def _extras_key(extras: tuple[Entity, ...]) -> Hashable:
    if not extras:
        return ()
    return json.dumps(
        [(str(e.ref), dict(e.attrs), [str(p) for p in e.parents]) for e in extras], sort_keys=True
    )


def _deny(reason: str, generation: int = -1) -> Decision:
    return Decision(allow=False, reasons=(reason,), generation=generation)


class AccessClient:
    """Read-only access decisions for one app over the published snapshot."""

    def __init__(
        self,
        *,
        app: str,
        source: SnapshotSource,
        engine: PolicyEngine,
        clock: Clock,
        max_cache_entries: int = 4096,
    ) -> None:
        self._app = app
        self._source = source
        self._engine = engine
        self._clock = clock
        self._active: _Active | None = None
        self._compile_error: str | None = None
        self._lock = threading.Lock()
        self._decisions = DecisionCache(max_entries=max_cache_entries)
        self._allowed = AllowedMemo(max_entries=max_cache_entries)

    def roles_of(self, email: str, groups: Iterable[str] | None) -> frozenset[str]:
        """The closure of the user's roles (direct + via verified groups); no Cedar evaluation."""
        loaded = self._source.current()
        if loaded is None:
            return frozenset()
        return roles.roles_of(loaded.snapshot, email, groups)

    def has_role(self, email: str, groups: Iterable[str] | None, role: str) -> bool:
        """``role in roles_of(email, groups)``."""
        return role in self.roles_of(email, groups)

    def is_authorized(self, req: Request) -> Decision:
        """Decide one request (deny by default, forbid beats permit)."""
        active = self._refresh()
        if active is None or active.compiled is None:
            return _deny(REASON_NO_SNAPSHOT if active is None else "snapshot-not-compiled")
        principal = user_id(req.principal)
        key: DecisionKey = (
            active.generation,
            principal,
            req.groups,
            req.action,
            req.resource,
            tuple(sorted(req.context.items())),
            _extras_key(req.extra_entities),
        )
        cached = self._decisions.get(key)
        if cached is not None:
            return cached
        self._check_extras(active, req.extra_entities)
        decision = self._decide(active, principal, req)
        self._decisions.put(key, decision)
        return decision

    def allowed(
        self, email: str, groups: Iterable[str] | None, action: ActionRef, resource_type: str
    ) -> frozenset[str]:
        """Ids of every ``resource_type`` entity ``action`` is allowed on (memoised per user + generation)."""
        active = self._refresh()
        if active is None or active.compiled is None:
            return frozenset()
        principal = user_id(email)
        verified = None if groups is None else frozenset(groups)
        key = CacheKey(
            user=principal, groups=verified, action=action, resource_type=resource_type,
            generation=active.generation,
        )  # fmt: skip
        memo = self._allowed.get(key)
        if memo is None:
            memo = self._allowed_ids(active, principal, verified, action, resource_type)
            self._allowed.put(key, memo)
        return memo

    def clear_cache(self) -> None:
        """Drop every memoised decision and ``allowed`` answer (they refill on demand)."""
        self._decisions.clear()
        self._allowed.clear()

    @property
    def generation(self) -> int | None:
        """The generation of the active snapshot (None before the first one)."""
        loaded = self._source.current()
        return None if loaded is None else loaded.snapshot.generation

    def health(self) -> Health:
        """Snapshot generation, age, last error and source kind."""
        health = self._source.health()
        if self._compile_error is not None and health.last_error is None:
            return replace(health, last_error=self._compile_error)
        return health

    def _refresh(self) -> _Active | None:
        loaded = self._source.current()
        if loaded is None:
            return None
        active = self._active
        if active is not None and active.generation == loaded.snapshot.generation:
            return active
        with self._lock:
            active = self._active
            if active is None or active.generation != loaded.snapshot.generation:
                active = self._compile(loaded)
                self._active = active
                self._decisions.clear()
                self._allowed.clear()
            return active

    def _compile(self, loaded: LoadedSnapshot) -> _Active:
        snap = loaded.snapshot
        compiled: CompiledPolicies | None
        try:
            compiled = self._engine.load(
                snap.policies, snap.schema_text, snap.entities, generation=snap.generation
            )
            self._compile_error = None
        except PolicyCompileError as exc:
            compiled = None
            self._compile_error = f"generation {snap.generation} does not compile: {exc}"
            log.error("%s (denying everything until a valid generation)", self._compile_error)
        namespace = next((a.namespace for a in snap.apps if a.name == self._app), None)
        users = frozenset(e.uid.id for e in snap.entities if e.uid.type == USER_TYPE)
        return _Active(
            loaded=loaded,
            generation=snap.generation,
            compiled=compiled,
            users=users,
            group_forbid=_mentions_group_forbid(loaded),
            app_namespace=namespace,
        )

    def _check_extras(self, active: _Active, extras: tuple[Entity, ...]) -> None:
        for entity in extras:
            for ref in (entity.ref, *entity.parents):
                if not self._may_supply(active, ref):
                    raise ForbiddenEntityError(
                        f"app {self._app!r} may not supply entity {ref} (own namespace only, never Hermes::)"
                    )

    @staticmethod
    def _may_supply(active: _Active, ref: EntityRef) -> bool:
        namespace = ref.namespace
        return (
            active.app_namespace is not None
            and namespace == active.app_namespace
            and namespace != HERMES_NAMESPACE
            and ref.type != USER_TYPE
        )

    def _decide(self, active: _Active, principal: str, req: Request) -> Decision:
        if principal not in active.users:
            return _deny(REASON_UNKNOWN_PRINCIPAL, active.generation)
        if req.groups is None and active.group_forbid:
            return _deny(REASON_GROUPS_UNKNOWN, active.generation)
        context = {**req.context, CONTEXT_APP: self._app}
        context.setdefault(CONTEXT_CLIENT, CLIENT_UNKNOWN)
        full = replace(req, principal=principal, context=context)
        assert active.compiled is not None
        [decision] = self._engine.decide(active.compiled, [full])
        return decision

    def _allowed_ids(
        self, active: _Active, principal: str, groups: frozenset[str] | None, action: ActionRef, rtype: str
    ) -> frozenset[str]:
        if principal not in active.users or (groups is None and active.group_forbid):
            return frozenset()
        compiled = active.compiled
        if compiled is None:
            return frozenset()
        context = {CONTEXT_CLIENT: CLIENT_UNKNOWN, CONTEXT_APP: self._app}
        resources = [e.uid.ref() for e in active.loaded.snapshot.entities if e.uid.type == rtype]
        requests = [
            Request(principal=principal, groups=groups, action=action, resource=r, context=context)
            for r in resources
        ]
        decisions = self._engine.decide(compiled, requests)
        return frozenset(r.id for r, d in zip(resources, decisions, strict=True) if d.allow)
