"""App lifespan: the scheduler starts with the app and stops cleanly on shutdown."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from fakes import FakeClock, FakeGateway, FakeGraph, FakeVerifier, MemoryLinksCache
from hermes_access_portal.app import create_app

if TYPE_CHECKING:
    from fastapi import FastAPI
    from hermes_access_portal.domain.settings import Settings


class _BlockingClock(FakeClock):
    """A clock whose ``sleep`` really waits (until cancelled) and signals when the scheduler is waiting."""

    def __init__(self) -> None:
        super().__init__()
        self.waiting = asyncio.Event()
        self.cancelled = False

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.waiting.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            self.cancelled = True
            raise


def _app(settings: Settings, clock: _BlockingClock) -> FastAPI:
    return create_app(
        settings,
        gateway=FakeGateway(),
        graph=FakeGraph(),
        cache=MemoryLinksCache(),
        verifier=FakeVerifier(),
        clock=clock,
    )


@pytest.mark.anyio
async def test_lifespan_starts_the_scheduler_and_cancels_it_on_shutdown(settings: Settings) -> None:
    clock = _BlockingClock()
    app = _app(settings, clock)
    async with app.router.lifespan_context(app):
        await asyncio.wait_for(clock.waiting.wait(), timeout=2)
        assert len(clock.sleeps) == 1
        assert not clock.cancelled
    assert clock.cancelled


@pytest.mark.anyio
async def test_lifespan_with_the_scheduler_off_starts_no_task(settings: Settings) -> None:
    clock = _BlockingClock()
    app = _app(replace(settings, sync_interval_seconds=0), clock)
    async with app.router.lifespan_context(app):
        await asyncio.sleep(0)
    assert clock.sleeps == []
