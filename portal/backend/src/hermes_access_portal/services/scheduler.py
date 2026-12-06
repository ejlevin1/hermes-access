"""The background loop that runs the Entra sync every ``PORTAL_SYNC_INTERVAL_SECONDS``."""

from __future__ import annotations

import logging
import random
from datetime import timedelta
from typing import Final

from hermes_access_portal.domain.errors import PortalError
from hermes_access_portal.ports import ClockPort
from hermes_access_portal.services.sync import SyncService

logger = logging.getLogger(__name__)

JITTER: Final = 0.10
"""The wait before each run varies by +/- this fraction of the interval."""


class SyncScheduler:
    """Runs ``SyncService.run_scheduled`` every ``interval_seconds`` until stopped (0 = never)."""

    def __init__(self, *, sync: SyncService, clock: ClockPort, interval_seconds: int) -> None:
        self._sync = sync
        self._clock = clock
        self._interval_seconds = interval_seconds
        self._stopped = False
        self._random = random.Random()

    async def run_forever(self) -> None:
        """Loop: sleep, run once, repeat; a failed run is logged and retried next interval."""
        if self._interval_seconds <= 0:
            return
        while not self._stopped:
            delay = self._interval_seconds * (1 + self._random.uniform(-JITTER, JITTER))
            self._sync.note_next_run(self._clock.now() + timedelta(seconds=delay))
            await self._clock.sleep(delay)
            if self._stopped:
                break
            await self.run_once()
        self._sync.note_next_run(None)

    async def run_once(self) -> None:
        """One scheduled run (logs failures, never raises)."""
        try:
            await self._sync.run_scheduled()
        except (PortalError, ValueError, OSError) as exc:
            logger.warning("scheduled entra sync failed: %s", type(exc).__name__)

    def stop(self) -> None:
        """Ask ``run_forever`` to return after the current step."""
        self._stopped = True
