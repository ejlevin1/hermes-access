"""``RateLimiter``: an in-memory sliding one-minute window per key (``Clock`` port, thread-safe)."""

from __future__ import annotations

import threading
from collections import deque
from typing import Final

from ..ports import Clock  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only

WINDOW_S: Final = 60.0
MAX_KEYS: Final = 10_000


class RateLimiter:
    """Allows ``per_minute`` hits per key in any 60 s window."""

    def __init__(self, per_minute: int, clock: Clock) -> None:
        self._limit = per_minute
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def blocked(self, key: str) -> bool:
        """True when ``key`` already used its allowance (does not count a hit)."""
        with self._lock:
            return len(self._window(key)) >= self._limit

    def hit(self, key: str) -> bool:
        """Count one hit; False when it exceeds the allowance (the hit is not recorded then)."""
        with self._lock:
            window = self._window(key)
            if len(window) >= self._limit:
                return False
            window.append(self._clock.now())
            return True

    def _window(self, key: str) -> deque[float]:
        now = self._clock.now()
        if len(self._hits) >= MAX_KEYS and key not in self._hits:
            self._hits = {k: w for k, w in self._hits.items() if w and now - w[-1] < WINDOW_S}
        window = self._hits.setdefault(key, deque())
        while window and now - window[0] >= WINDOW_S:
            window.popleft()
        return window
