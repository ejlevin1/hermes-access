"""``AccessApiService``: the API's use cases as pure functions of ``AdminApi`` (no HTTP, no I/O).

Routes parse a body into a model of ``hermes_access_client.domain.access_api``, call one method with the
verified caller and return its model as JSON. Admin errors map to ``ApiError`` here.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

from hermes_access_admin.domain.changes import Actor, ChangeSet, ProvisionUser, SyncEntraGroups
from hermes_access_admin.domain.errors import (
    AccessAdminError,
    ConflictError,
    GenerationMovedError,
    NotFoundError,
    OwnershipError,
    ValidationFailedError,
)
from hermes_access_admin.domain.records import EntraGroup
from hermes_access_admin.domain.reports import ChangeResult, CheckRequest, UserView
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
    EntraGroupBody,
    EntraGroupsRequest,
    EntraGroupsResponse,
    EntraSyncRequest,
    EntraSyncResponse,
    GroupsResponse,
    IssueBody,
    LinksResponse,
    MeResponse,
    MyAppsResponse,
    PoliciesResponse,
    RolesResponse,
    UserBody,
    UsersResponse,
)
from hermes_access_client.domain.errors import HermesAccessError
from hermes_access_client.domain.refs import ActionRef

from ..ports import VerifiedIdentity  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only
from . import mapping as m
from .errors import ApiError

T = TypeVar("T")
_HERMES = "Hermes"


def actor_of(caller: VerifiedIdentity) -> Actor:
    """The audit actor of a portal request."""
    return Actor(kind="web", name=caller.email, via="portal")


def _mapped(exc: AccessAdminError) -> ApiError:
    if isinstance(exc, GenerationMovedError):
        return ApiError(409, "generation_moved", "the store changed; re-read and retry")
    if isinstance(exc, OwnershipError):
        return ApiError(409, "owned", f"{exc.object} is owned by {exc.owner}")
    if isinstance(exc, ConflictError):
        return ApiError(409, "conflict", str(exc))
    if isinstance(exc, NotFoundError):
        return ApiError(404, "not_found", str(exc))
    if isinstance(exc, ValidationFailedError):
        return ApiError(422, "validation", str(exc))
    return ApiError(500, "internal", "internal error")


def _guard(call: Callable[[], T]) -> T:
    try:
        return call()
    except AccessAdminError as exc:
        raise _mapped(exc) from exc
    except HermesAccessError as exc:
        raise ApiError(422, "validation", str(exc)) from exc


def _groups(groups: tuple[EntraGroupBody, ...]) -> tuple[EntraGroup, ...]:
    return tuple(EntraGroup(id=g.id, name=g.name) for g in groups)


class AccessApiService:
    """Every ``/access/v1`` use case except health (which needs no admin)."""

    def __init__(self, admin: AdminApi) -> None:
        self._admin = admin

    # -- self-service ------------------------------------------------------------------------------

    def me(self, caller: VerifiedIdentity) -> MeResponse:
        """Provision on first visit and describe the caller; disabled -> 403 ``user_disabled``."""
        result = _guard(lambda: self._admin.provision(caller.email, name=None, actor=actor_of(caller)))
        view = result.user
        if view.state == "disabled":
            raise ApiError(403, "user_disabled", "this account is disabled")
        return MeResponse(
            email=view.email,
            name=view.name,
            state=view.state,
            roles=view.roles,
            groups=view.groups,
            first_seen=view.first_seen,
            last_seen=view.last_seen,
            provisioned=result.provisioned,
        )

    def my_apps(self, caller: VerifiedIdentity) -> MyAppsResponse:
        """The landing links the caller may see."""
        links = _guard(lambda: self._admin.visible_links(caller.email))
        return MyAppsResponse(apps=tuple(m.app_link_body(link) for link in links))

    def my_entra_groups(self, caller: VerifiedIdentity, body: EntraGroupsRequest) -> EntraGroupsResponse:
        """Replace the caller's own ``sync:entra`` memberships."""
        actor = actor_of(caller)
        result = _guard(lambda: self._admin.provision(caller.email, name=body.display_name, actor=actor))
        if result.user.state == "disabled":
            raise ApiError(403, "user_disabled", "this account is disabled")
        change = ChangeSet(ops=(SyncEntraGroups(email=caller.email, groups=_groups(body.groups)),))
        applied = _guard(
            lambda: self._admin.apply(change, dry_run=False, actor=actor, reason="entra group sync")
        )
        return EntraGroupsResponse(groups=tuple(g.id for g in body.groups), generation=applied.generation)

    # -- admin reads -------------------------------------------------------------------------------

    def users(self) -> UsersResponse:
        """``GET admin/users``."""
        return UsersResponse(users=tuple(m.user_body(v) for v in _guard(self._admin.list_users)))

    def user(self, email: str) -> UserBody:
        """``GET admin/users/{email}``; 404 ``not_found``."""
        view: UserView = _guard(lambda: self._admin.user_view(email.lower()))
        return m.user_body(view)

    def roles(self) -> RolesResponse:
        """``GET admin/roles``."""
        records = _guard(lambda: self._admin.list_entities("role"))
        return RolesResponse(roles=tuple(m.role_body(r) for r in records))

    def groups(self) -> GroupsResponse:
        """``GET admin/groups``."""
        records = _guard(lambda: self._admin.list_entities("group"))
        return GroupsResponse(groups=tuple(m.group_body(r) for r in records))

    def policies(self) -> PoliciesResponse:
        """``GET admin/policies``."""
        return PoliciesResponse(policies=tuple(m.policy_body(p) for p in _guard(self._admin.list_policies)))

    def apps(self) -> AppsResponse:
        """``GET admin/apps``."""
        return AppsResponse(apps=tuple(m.app_body(a) for a in _guard(self._admin.list_apps)))

    def links(self) -> LinksResponse:
        """``GET admin/links``."""
        return LinksResponse(links=tuple(m.stored_link_body(x) for x in _guard(self._admin.list_links)))

    def default_roles(self) -> DefaultRolesResponse:
        """``GET admin/default-roles``."""
        return DefaultRolesResponse(
            roles=_guard(self._admin.default_roles), generation=_guard(self._admin.generation)
        )

    def audit(self, query: AuditQuery) -> AuditResponse:
        """``GET admin/audit?since&who&limit``."""
        entries = _guard(lambda: self._admin.audit(query.since, query.who))
        return AuditResponse(entries=tuple(m.audit_body(e) for e in entries[: query.limit]))

    def check(self, body: CheckRequestBody) -> CheckResponse:
        """``POST admin/check``."""
        request = CheckRequest(
            email=body.email.lower(),
            groups=None if body.groups is None else frozenset(body.groups),
            action=ActionRef(_HERMES, body.action),
            resource=m.ref(body.resource),
            context=dict(body.context),
        )
        result = _guard(lambda: self._admin.check(request))
        return CheckResponse(
            allow=result.allow,
            policy_ids=result.policy_ids,
            generation=result.generation,
            errors=result.errors,
        )

    # -- admin writes ------------------------------------------------------------------------------

    def preview(self, caller: VerifiedIdentity, body: ChangesPreviewRequest) -> ChangesPreviewResponse:
        """``POST admin/changes:preview``: impact, validation, ownership errors, generation."""
        change = ChangeSet(ops=tuple(m.to_change_op(op) for op in body.ops))
        generation = _guard(self._admin.generation)
        try:
            result = self._admin.apply(change, dry_run=True, actor=actor_of(caller), reason="preview")
        except OwnershipError as exc:
            issue = IssueBody(code="owned", message=str(exc), subject=exc.object)
            return ChangesPreviewResponse(valid=False, ownership=(issue,), generation=generation)
        except ValidationFailedError as exc:
            issue = IssueBody(code="validation", message=str(exc))
            return ChangesPreviewResponse(valid=False, validation=(issue,), generation=generation)
        except AccessAdminError as exc:
            raise _mapped(exc) from exc
        return ChangesPreviewResponse(
            valid=all(t.passed for t in result.tests),
            impact=m.impact_body(result.impact),
            tests=tuple(m.policy_test_body(t) for t in result.tests),
            generation=generation,
        )

    def apply(self, caller: VerifiedIdentity, body: ChangesRequest) -> ChangesResponse:
        """``POST admin/changes`` as ``Actor(kind="web", name=email, via="portal")``; 409 on a moved
        generation or an owned row."""
        change = ChangeSet(ops=tuple(m.to_change_op(op) for op in body.ops))
        result: ChangeResult = _guard(
            lambda: self._admin.apply(
                change,
                dry_run=False,
                actor=actor_of(caller),
                reason=body.reason,
                expected_generation=body.expected_generation,
            )
        )
        return ChangesResponse(
            applied=result.applied,
            generation=result.generation,
            published=result.published,
            impact=m.impact_body(result.impact),
            tests=tuple(m.policy_test_body(t) for t in result.tests),
        )

    def sync_entra(self, caller: VerifiedIdentity, body: EntraSyncRequest) -> EntraSyncResponse:
        """``POST admin/sync/entra``: one atomic change (unknown users are invited first)."""
        ops: list[ProvisionUser | SyncEntraGroups] = []
        provisioned: set[str] = set()
        for user in body.users:
            email = user.email.lower()
            if email not in provisioned and not self._exists(email):
                provisioned.add(email)
                ops.append(ProvisionUser(email=email, name=user.display_name, state="invited"))
            ops.append(SyncEntraGroups(email=email, groups=_groups(user.groups)))
        if not ops:
            return EntraSyncResponse(users=0, generation=None)
        change = ChangeSet(ops=tuple(ops))
        applied = _guard(
            lambda: self._admin.apply(change, dry_run=False, actor=actor_of(caller), reason="entra sync")
        )
        return EntraSyncResponse(users=len(body.users), generation=applied.generation)

    def _exists(self, email: str) -> bool:
        try:
            self._admin.user_view(email)
        except NotFoundError:
            return False
        except AccessAdminError as exc:
            raise _mapped(exc) from exc
        return True
