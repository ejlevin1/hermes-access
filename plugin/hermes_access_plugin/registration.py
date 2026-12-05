"""``register`` logic: gate by ``tools.profiles``, register the tools, then sync and republish when behind."""

from __future__ import annotations

import logging
from typing import Protocol

from hermes_access_admin.domain.errors import AccessAdminError
from hermes_access_client.domain.errors import HermesAccessError
from hermes_access_client.domain.settings import AccessSettings

from .runtime import Deps, ToolHandler
from .tools.catalog import TOOLS, TOOLSET

log = logging.getLogger(__name__)


class PluginContext(Protocol):
    """The slice of Hermes' ``PluginContext`` the plugin uses."""

    @property
    def profile_name(self) -> str:
        """The loading profile."""
        ...

    def register_tool(
        self, *, name: str, toolset: str, schema: dict[str, object], handler: object, **kw: object
    ) -> object:
        """Register one tool."""
        ...


def register_tools(ctx: PluginContext, deps: Deps) -> None:
    """Register the tools for ``ctx.profile_name`` when ``tools.profiles`` lists it; never raises.

    Sync and republish run first, so a store error leaves the profile with no tools (one warning).
    """
    profile = ctx.profile_name
    try:
        settings = deps.load_settings()
        if profile not in settings.tools.profiles:
            log.info("hermes-access: profile %r is not in tools.profiles; no tools registered", profile)
            return
        sync_and_republish(deps, settings)
        for spec in TOOLS:
            ctx.register_tool(
                name=spec.name,
                toolset=TOOLSET,
                schema=spec.schema(),
                handler=ToolHandler(spec, profile, deps),
                description=spec.description,
                emoji="🔐",
            )
    except (HermesAccessError, AccessAdminError, OSError, NotImplementedError) as exc:
        log.warning("hermes-access: plugin disabled for profile %r: %s", profile, exc)


def sync_and_republish(deps: Deps, settings: AccessSettings) -> None:
    """Sync the inventory; publish when no snapshot exists or its generation is behind the store's."""
    admin = deps.build_admin(settings)
    report = admin.sync()
    published = deps.published_generation(settings)
    behind = published is None or (report.generation is not None and published < report.generation)
    if behind:
        result = admin.publish()
        log.info("hermes-access: republished snapshot generation %s", result.generation)
