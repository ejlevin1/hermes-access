"""The background loop that runs the Entra sync every ``PORTAL_SYNC_INTERVAL_SECONDS``."""

from __future__ import annotations

import logging

from hermes_access_portal.ports import ClockPort
from hermes_access_portal.services.sync import SyncService

logger = logging.getLogger(__name__)


class SyncScheduler:
    """Runs ``SyncService.run_scheduled`` every ``interval_seconds`` until stopped (0 = never)."""

    def __init__(self, *, sync: SyncService, clock: ClockPort, interval_seconds: int) -> None:
        self._sync = sync
        self._clock = clock
        self._interval_seconds = interval_seconds

    async def run_forever(self) -> None:
        """Loop: sleep, run once, repeat; a failed run is logged and retried next interval."""
        raise NotImplementedError

    async def run_once(self) -> None:
        """One scheduled run (logs failures, never raises)."""
        raise NotImplementedError

    def stop(self) -> None:
        """Ask ``run_forever`` to return after the current step."""
        raise NotImplementedError
