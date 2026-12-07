"""BFF-only wire models (``schema/portal-bff-v1.schema.json``); the plugin's models are reused, not copied."""

from __future__ import annotations

from datetime import datetime
from typing import Final, Literal, TypeAlias

from hermes_access_client.domain.access_api import AppLinkBody
from hermes_access_client.domain.access_api_ops import API_STRICT
from pydantic import BaseModel

GatewayState: TypeAlias = Literal["reachable", "unreachable", "unconfigured"]
"""What ``/healthz`` reports about the plugin gateway."""

PortalErrorCode: TypeAlias = Literal[
    "gateway_unreachable",
    "gateway_error",
    "graph_unavailable",
    "not_configured",
    "not_found",
    "bad_request",
]
"""Error codes the BFF itself emits (the plugin's own codes pass through verbatim)."""


class PortalAppsResponse(BaseModel):
    """``GET /api/me/apps``: the caller's links; ``stale`` when served from the last-good cache."""

    model_config = API_STRICT

    apps: tuple[AppLinkBody, ...] = ()
    stale: bool = False
    cached_at: datetime | None = None


class PortalSessionInfo(BaseModel):
    """``GET /api/me/session``: where the "Log out" link points (``""`` = show no link)."""

    model_config = API_STRICT

    logout_url: str = ""


class PortalSyncRequest(BaseModel):
    """``POST /admin/api/sync/entra``: the users to sync (empty = every non-disabled user)."""

    model_config = API_STRICT

    emails: tuple[str, ...] = ()


class SyncIssue(BaseModel):
    """One user a sync run skipped or failed, with a human reason (never secrets)."""

    model_config = API_STRICT

    email: str
    reason: str


class PortalSyncResult(BaseModel):
    """The outcome of one Entra sync run."""

    model_config = API_STRICT

    synced: int = 0
    skipped: tuple[SyncIssue, ...] = ()
    failed: tuple[SyncIssue, ...] = ()


class PortalSyncStatus(BaseModel):
    """``GET /admin/api/sync/status``: scheduler configuration and the last run."""

    model_config = API_STRICT

    enabled: bool
    graph_configured: bool
    admin_session: bool
    interval_seconds: int
    last_run_at: datetime | None = None
    last_ok_at: datetime | None = None
    next_run_at: datetime | None = None
    last_error: str | None = None


class PortalHealth(BaseModel):
    """``GET /healthz`` (no auth, no secrets; 200 even when the gateway is down)."""

    model_config = API_STRICT

    status: Literal["ok"] = "ok"
    version: str
    gateway: GatewayState
    graph_configured: bool


class PortalErrorDetail(BaseModel):
    """A machine ``code`` and a human ``message``."""

    model_config = API_STRICT

    code: PortalErrorCode
    message: str


class PortalErrorBody(BaseModel):
    """BFF-originated errors: ``{"error": {"code", "message"}}`` (the shape of the plugin's ``ErrorBody``)."""

    model_config = API_STRICT

    error: PortalErrorDetail


PORTAL_WIRE_MODELS: Final[tuple[type[BaseModel], ...]] = (
    PortalAppsResponse,
    PortalSessionInfo,
    PortalSyncRequest,
    PortalSyncResult,
    PortalSyncStatus,
    PortalHealth,
    PortalErrorBody,
)
"""Every top-level BFF wire model (one ``$defs`` entry each, plus their nested models)."""
