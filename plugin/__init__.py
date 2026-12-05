"""Hermes plugin entry: ``register(ctx)`` is the composition root (headless: tools only, no hooks)."""

from __future__ import annotations

import logging

log = logging.getLogger(__name__)


def register(ctx: object) -> None:
    """Called once by Hermes; never raises (a failure logs one warning and registers nothing)."""
    try:
        from .hermes_access_plugin.registration import register_tools  # noqa: PLC0415
        from .hermes_access_plugin.wiring import real_deps  # noqa: PLC0415

        register_tools(ctx, real_deps())  # type: ignore[arg-type]
    except Exception as exc:
        log.warning("hermes-access plugin not loaded: %s", exc)
