"""``SystemClock``: the real ``Clock``."""

from __future__ import annotations

import time


class SystemClock:
    """Wall-clock time in epoch seconds."""

    def now(self) -> float:
        """Seconds since the epoch."""
        return time.time()
