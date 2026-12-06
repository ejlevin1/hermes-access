"""``AccessApiService``: the API's use cases as pure functions of ``AdminApi`` (no HTTP, no I/O).

Routes parse a body into a model of ``hermes_access_client.domain.access_api``, call one method with the
verified caller and return its model as JSON. Admin errors map to ``ApiError`` here (lane plugin
implements every method).
"""

from __future__ import annotations

from hermes_access_admin.services.api import AdminApi
from hermes_access_client.domain.access_api import (
    AppsResponse,
    AuditQuery,
    AuditResponse,
    ChangesPreviewRequest,
    ChangesPreviewResponse,
    ChangesRequest,
    ChangesResponse,
    CheckRequestBody,
    CheckResponse,
    DefaultRolesResponse,
    EntraGroupsRequest,
    EntraGroupsResponse,
    EntraSyncRequest,
    EntraSyncResponse,
    GroupsResponse,
    LinksResponse,
    MeResponse,
    MyAppsResponse,
    PoliciesResponse,
    RolesResponse,
    UserBody,
    UsersResponse,
)

from ..ports import VerifiedIdentity  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only

_TODO = "the access API is not implemented yet"


class AccessApiService:
    """Every ``/access/v1`` use case except health (which needs no admin)."""

    def __init__(self, admin: AdminApi) -> None:
        self._admin = admin

    def me(self, caller: VerifiedIdentity) -> MeResponse:
        """Provision on first visit and describe the caller; disabled -> 403 ``user_disabled``."""
        raise NotImplementedError(_TODO)

    def my_apps(self, caller: VerifiedIdentity) -> MyAppsResponse:
        """The landing links the caller may see."""
        raise NotImplementedError(_TODO)

    def my_entra_groups(self, caller: VerifiedIdentity, body: EntraGroupsRequest) -> EntraGroupsResponse:
        """Replace the caller's own ``sync:entra`` memberships."""
        raise NotImplementedError(_TODO)

    def users(self) -> UsersResponse:
        """``GET admin/users``."""
        raise NotImplementedError(_TODO)

    def user(self, email: str) -> UserBody:
        """``GET admin/users/{email}``; 404 ``not_found``."""
        raise NotImplementedError(_TODO)

    def roles(self) -> RolesResponse:
        """``GET admin/roles``."""
        raise NotImplementedError(_TODO)

    def groups(self) -> GroupsResponse:
        """``GET admin/groups``."""
        raise NotImplementedError(_TODO)

    def policies(self) -> PoliciesResponse:
        """``GET admin/policies``."""
        raise NotImplementedError(_TODO)

    def apps(self) -> AppsResponse:
        """``GET admin/apps``."""
        raise NotImplementedError(_TODO)

    def links(self) -> LinksResponse:
        """``GET admin/links``."""
        raise NotImplementedError(_TODO)

    def default_roles(self) -> DefaultRolesResponse:
        """``GET admin/default-roles``."""
        raise NotImplementedError(_TODO)

    def audit(self, query: AuditQuery) -> AuditResponse:
        """``GET admin/audit?since&who&limit``."""
        raise NotImplementedError(_TODO)

    def check(self, body: CheckRequestBody) -> CheckResponse:
        """``POST admin/check``."""
        raise NotImplementedError(_TODO)

    def preview(self, caller: VerifiedIdentity, body: ChangesPreviewRequest) -> ChangesPreviewResponse:
        """``POST admin/changes:preview``: impact, validation, ownership errors, generation."""
        raise NotImplementedError(_TODO)

    def apply(self, caller: VerifiedIdentity, body: ChangesRequest) -> ChangesResponse:
        """``POST admin/changes`` as ``Actor(kind="web", name=email, via="portal")``; 409 on a moved
        generation or an owned row."""
        raise NotImplementedError(_TODO)

    def sync_entra(self, caller: VerifiedIdentity, body: EntraSyncRequest) -> EntraSyncResponse:
        """``POST admin/sync/entra``."""
        raise NotImplementedError(_TODO)
