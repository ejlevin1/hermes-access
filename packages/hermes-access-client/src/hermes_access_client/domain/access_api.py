"""Bodies of the ``/access/v1`` HTTP API (pydantic, ``extra="forbid"``): every request and response, plus
``ErrorBody``. ``schemas/access-api-v1.schema.json`` is generated from ``API_MODELS``; the portal's
TypeScript client is generated from that file."""

from __future__ import annotations

from datetime import datetime
from typing import Final, Literal, TypeAlias

from pydantic import BaseModel

from hermes_access_client.domain.access_api_admin import (
    AppBody,
    AppsResponse,
    AuditEntryBody,
    AuditQuery,
    AuditResponse,
    ChangesPreviewRequest,
    ChangesPreviewResponse,
    ChangesRequest,
    ChangesResponse,
    CheckRequestBody,
    CheckResponse,
    DefaultRolesResponse,
    Email,
    EntraGroupBody,
    EntraSyncRequest,
    EntraSyncResponse,
    EntraSyncUser,
    GroupBody,
    GroupsResponse,
    ImpactBody,
    ImpactEntryBody,
    IssueBody,
    LinksResponse,
    PoliciesResponse,
    PolicyBody,
    PolicyTestBody,
    RoleBody,
    RolesResponse,
    StoredLinkBody,
    UserBody,
    UsersResponse,
    UserStateName,
)
from hermes_access_client.domain.access_api_ops import (
    API_OP_TAGS,
    API_STRICT,
    ApiOp,
    ApplyDefaultRolesToAllOp,
    AssignMembershipOp,
    AttrValue,
    EntityRefBody,
    EntityTypeName,
    GrantPolicyOp,
    LinkBody,
    ProvisionUserOp,
    RemoveEntityOp,
    RemoveLinkOp,
    RemoveMembershipOp,
    RemovePolicyOp,
    SetDefaultRolesOp,
    SetPolicyEnabledOp,
    SetUserStateOp,
    UpsertEntityOp,
    UpsertLinkOp,
)

ErrorCode: TypeAlias = Literal[
    "token_invalid",
    "jwt_invalid",
    "admin_required",
    "user_disabled",
    "not_found",
    "generation_moved",
    "owned",
    "conflict",
    "body_too_large",
    "validation",
    "op_not_allowed",
    "rate_limited",
    "auth_unavailable",
    "not_configured",
    "internal",
]


class ErrorDetail(BaseModel):
    """A machine ``code`` and a human ``message`` (never secrets or internals)."""

    model_config = API_STRICT

    code: ErrorCode
    message: str


class ErrorBody(BaseModel):
    """Every non-2xx response: ``{"error": {"code", "message"}}``."""

    model_config = API_STRICT

    error: ErrorDetail


class HealthResponse(BaseModel):
    """``GET health`` (no auth; no secrets or counts)."""

    model_config = API_STRICT

    status: Literal["ok"] = "ok"
    api: Literal["v1"] = "v1"
    version: str
    configured: bool


class MeResponse(BaseModel):
    """``GET me``: the caller (provisioned on first visit; ``provisioned`` True on that call)."""

    model_config = API_STRICT

    email: str
    name: str | None = None
    state: UserStateName
    roles: tuple[str, ...] = ()
    groups: tuple[str, ...] = ()
    first_seen: datetime | None = None
    last_seen: datetime | None = None
    provisioned: bool = False


class AppLinkBody(BaseModel):
    """A landing link the caller may see."""

    model_config = API_STRICT

    id: str
    title: str
    url: str
    icon: str | None = None
    description: str = ""


class MyAppsResponse(BaseModel):
    """``GET me/apps``: visible links, ordered by position."""

    model_config = API_STRICT

    apps: tuple[AppLinkBody, ...] = ()


class EntraGroupsRequest(BaseModel):
    """``POST me/entra-groups``: the caller's own Entra groups (replaces their ``sync:entra`` memberships)."""

    model_config = API_STRICT

    display_name: str | None = None
    groups: tuple[EntraGroupBody, ...]


class EntraGroupsResponse(BaseModel):
    """The caller's synced group ids and the new generation (None when nothing changed)."""

    model_config = API_STRICT

    groups: tuple[str, ...] = ()
    generation: int | None = None


API_MODELS: Final[tuple[type[BaseModel], ...]] = (
    ErrorBody,
    HealthResponse,
    MeResponse,
    MyAppsResponse,
    EntraGroupsRequest,
    EntraGroupsResponse,
    UsersResponse,
    UserBody,
    RolesResponse,
    GroupsResponse,
    PoliciesResponse,
    AppsResponse,
    LinksResponse,
    DefaultRolesResponse,
    AuditQuery,
    AuditResponse,
    CheckRequestBody,
    CheckResponse,
    ChangesPreviewRequest,
    ChangesPreviewResponse,
    ChangesRequest,
    ChangesResponse,
    EntraSyncRequest,
    EntraSyncResponse,
)
"""Every top-level body of the API, in route order (``$defs`` of ``access-api-v1.schema.json``)."""

__all__ = [
    "API_MODELS",
    "API_OP_TAGS",
    "ApiOp",
    "AppBody",
    "AppLinkBody",
    "ApplyDefaultRolesToAllOp",
    "AppsResponse",
    "AssignMembershipOp",
    "AttrValue",
    "AuditEntryBody",
    "AuditQuery",
    "AuditResponse",
    "ChangesPreviewRequest",
    "ChangesPreviewResponse",
    "ChangesRequest",
    "ChangesResponse",
    "CheckRequestBody",
    "CheckResponse",
    "DefaultRolesResponse",
    "Email",
    "EntityRefBody",
    "EntityTypeName",
    "EntraGroupBody",
    "EntraGroupsRequest",
    "EntraGroupsResponse",
    "EntraSyncRequest",
    "EntraSyncResponse",
    "EntraSyncUser",
    "ErrorBody",
    "ErrorCode",
    "ErrorDetail",
    "GrantPolicyOp",
    "GroupBody",
    "GroupsResponse",
    "HealthResponse",
    "ImpactBody",
    "ImpactEntryBody",
    "IssueBody",
    "LinkBody",
    "LinksResponse",
    "MeResponse",
    "MyAppsResponse",
    "PoliciesResponse",
    "PolicyBody",
    "PolicyTestBody",
    "ProvisionUserOp",
    "RemoveEntityOp",
    "RemoveLinkOp",
    "RemoveMembershipOp",
    "RemovePolicyOp",
    "RoleBody",
    "RolesResponse",
    "SetDefaultRolesOp",
    "SetPolicyEnabledOp",
    "SetUserStateOp",
    "StoredLinkBody",
    "UpsertEntityOp",
    "UpsertLinkOp",
    "UserBody",
    "UserStateName",
    "UsersResponse",
]
