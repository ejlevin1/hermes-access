"""Bounded LRU memos of the client: decisions and ``allowed`` answers (cleared on a new generation)."""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Hashable
from dataclasses import dataclass
from typing import Generic, TypeVar

from hermes_access_client.domain.decision import Decision
from hermes_access_client.domain.refs import ActionRef

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")

DecisionKey = tuple[Hashable, ...]
"""(generation, principal, groups, action, resource, context key, extra-entities key)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class CacheKey:
    """What an ``allowed`` answer depends on."""

    user: str
    groups: frozenset[str] | None
    action: ActionRef
    resource_type: str
    generation: int


class BoundedLru(Generic[K, V]):
    """Thread-safe LRU map holding at most ``max_entries`` entries (least recently used goes first)."""

    def __init__(self, *, max_entries: int = 4096) -> None:
        self._max_entries = max_entries
        self._items: OrderedDict[K, V] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: K) -> V | None:
        """The cached value (refreshing its recency), or None."""
        with self._lock:
            value = self._items.get(key)
            if value is not None:
                self._items.move_to_end(key)
            return value

    def put(self, key: K, value: V) -> None:
        """Store ``value``, evicting the least recently used entries beyond the bound."""
        with self._lock:
            self._items[key] = value
            self._items.move_to_end(key)
            while len(self._items) > self._max_entries:
                self._items.popitem(last=False)

    def clear(self) -> None:
        """Drop every entry (a new generation invalidates all of them)."""
        with self._lock:
            self._items.clear()

    def __len__(self) -> int:
        return len(self._items)


DecisionCache = BoundedLru[DecisionKey, Decision]
AllowedMemo = BoundedLru[CacheKey, frozenset[str]]
