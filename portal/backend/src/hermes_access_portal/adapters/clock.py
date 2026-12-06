"""``ClockPort`` on the system clock and asyncio."""

from __future__ import annotations

from datetime import datetime


class SystemClock:
    """UTC wall clock; ``sleep`` is ``asyncio.sleep``."""

    def now(self) -> datetime:
        """The current UTC time."""
        raise NotImplementedError

    async def sleep(self, seconds: float) -> None:
        """Wait ``seconds``."""
        raise NotImplementedError
