// Synthetic test data: one `make<Model>(overrides?)` factory per generated wire model (src/api/generated/).
// Public repo: only example.com users, the roles admin/household, profile assistant, boards main/ops,
// app example-app and zero UUIDs. fixtures.test.ts fails when a generated model has no factory here.
import type {
  AppBody,
  AppLinkBody,
  ApplyDefaultRolesToAllOp,
  AppsResponse,
  AssignMembershipOp,
  Attrs,
  AuditEntryBody,
  AuditQuery,
  AuditResponse,
  ChangesPreviewRequest,
  ChangesPreviewResponse,
  ChangesRequest,
  ChangesResponse,
  CheckRequestBody,
  CheckResponse,
  Context,
  DefaultRolesResponse,
  EntityRefBody,
  EntraGroupBody,
  EntraGroupsRequest,
  EntraGroupsResponse,
  EntraSyncRequest,
  EntraSyncResponse,
  EntraSyncUser,
  ErrorBody,
  ErrorDetail,
  GrantPolicyOp,
  GroupBody,
  GroupsResponse,
  HealthResponse,
  ImpactBody,
  ImpactEntryBody,
  IssueBody,
  LinkBody,
  LinksResponse,
  MeResponse,
  MyAppsResponse,
  PoliciesResponse,
  PolicyBody,
  PolicyTestBody,
  ProvisionUserOp,
  RemoveEntityOp,
  RemoveLinkOp,
  RemoveMembershipOp,
  RemovePolicyOp,
  RoleBody,
  RolesResponse,
  SetDefaultRolesOp,
  SetPolicyEnabledOp,
  SetUserStateOp,
  StoredLinkBody,
  UpsertEntityOp,
  UpsertLinkOp,
  UserBody,
  UsersResponse,
} from "../api/generated/access";
import type {
  PortalAppsResponse,
  PortalErrorBody,
  PortalErrorDetail,
  PortalHealth,
  PortalSessionInfo,
  PortalSyncRequest,
  PortalSyncResult,
  PortalSyncStatus,
  SyncIssue,
} from "../api/generated/portal";

export const ALICE = "alice@example.com";
export const BOB = "bob@example.com";
export const ZERO_UUID = "00000000-0000-0000-0000-000000000000";
export const AT = "2026-01-02T03:04:05Z";

type Over<T> = Partial<T>;

// --- shared pieces -------------------------------------------------------------------------------------------
export const makeEntityRefBody = (o: Over<EntityRefBody> = {}): EntityRefBody => ({
  type: "Hermes::User",
  id: ALICE,
  ...o,
});
export const makeErrorDetail = (o: Over<ErrorDetail> = {}): ErrorDetail => ({
  code: "validation",
  message: "Something is wrong.",
  ...o,
});
export const makeErrorBody = (o: Over<ErrorDetail> = {}): ErrorBody => ({ error: makeErrorDetail(o) });
export const makeIssueBody = (o: Over<IssueBody> = {}): IssueBody => ({
  code: "unknown_role",
  message: "Role household does not exist.",
  subject: "household",
  ...o,
});
export const makeAttrs = (o: Attrs = {}): Attrs => ({ ...o });
export const makeContext = (o: Context = {}): Context => ({ ...o });

// --- me / landing --------------------------------------------------------------------------------------------
export const makeMeResponse = (o: Over<MeResponse> = {}): MeResponse => ({
  email: ALICE,
  name: "Alice Example",
  state: "active",
  roles: ["household"],
  groups: [],
  first_seen: AT,
  last_seen: AT,
  provisioned: false,
  ...o,
});
export const makeAppLinkBody = (o: Over<AppLinkBody> = {}): AppLinkBody => ({
  id: "example-app",
  title: "Example app",
  url: "https://example.com/app",
  description: "An example app.",
  icon: null,
  ...o,
});
export const makeMyAppsResponse = (o: Over<MyAppsResponse> = {}): MyAppsResponse => ({
  apps: [makeAppLinkBody()],
  ...o,
});

// --- admin reads ---------------------------------------------------------------------------------------------
export const makeUserBody = (o: Over<UserBody> = {}): UserBody => ({
  email: ALICE,
  name: "Alice Example",
  state: "active",
  owner: "admin",
  roles: ["household"],
  groups: [],
  first_seen: AT,
  last_seen: AT,
  defaults_applied_at: AT,
  ...o,
});
export const makeUsersResponse = (o: Over<UsersResponse> = {}): UsersResponse => ({
  users: [makeUserBody(), makeUserBody({ email: BOB, name: "Bob Example", roles: [] })],
  ...o,
});
export const makeRoleBody = (o: Over<RoleBody> = {}): RoleBody => ({
  id: "household",
  description: "People in the household.",
  owner: "admin",
  parents: [],
  ...o,
});
export const makeRolesResponse = (o: Over<RolesResponse> = {}): RolesResponse => ({
  roles: [makeRoleBody({ id: "admin", description: "Operators." }), makeRoleBody()],
  ...o,
});
export const makeGroupBody = (o: Over<GroupBody> = {}): GroupBody => ({
  id: ZERO_UUID,
  kind: "entra",
  name: "Household",
  owner: "sync:entra",
  parents: [],
  ...o,
});
export const makeGroupsResponse = (o: Over<GroupsResponse> = {}): GroupsResponse => ({
  groups: [makeGroupBody()],
  ...o,
});
export const makePolicyBody = (o: Over<PolicyBody> = {}): PolicyBody => ({
  id: "household-assistant",
  text: 'permit (principal in Hermes::Role::"household", action, resource == Hermes::Profile::"assistant");',
  owner: "admin",
  enabled: true,
  ...o,
});
export const makePoliciesResponse = (o: Over<PoliciesResponse> = {}): PoliciesResponse => ({
  policies: [makePolicyBody()],
  ...o,
});
export const makeAppBody = (o: Over<AppBody> = {}): AppBody => ({
  name: "example-app",
  namespace: "ExampleApp",
  manifest_v: 2,
  ...o,
});
export const makeAppsResponse = (o: Over<AppsResponse> = {}): AppsResponse => ({
  apps: [makeAppBody()],
  ...o,
});
export const makeLinkBody = (o: Over<LinkBody> = {}): LinkBody => ({
  id: "example-app",
  title: "Example app",
  url: "https://example.com/app",
  description: "An example app.",
  icon: null,
  position: 0,
  roles: ["household"],
  ...o,
});
export const makeStoredLinkBody = (o: Over<StoredLinkBody> = {}): StoredLinkBody => ({
  ...makeLinkBody(),
  owner: "app:example-app",
  ...o,
});
export const makeLinksResponse = (o: Over<LinksResponse> = {}): LinksResponse => ({
  links: [makeStoredLinkBody()],
  ...o,
});
export const makeDefaultRolesResponse = (o: Over<DefaultRolesResponse> = {}): DefaultRolesResponse => ({
  generation: 7,
  roles: ["household"],
  ...o,
});
export const makeAuditEntryBody = (o: Over<AuditEntryBody> = {}): AuditEntryBody => ({
  at: AT,
  actor_kind: "web",
  actor_name: ALICE,
  reason: "Give Bob household access",
  outcome: "applied",
  generation: 7,
  ops: [],
  via: "portal",
  ...o,
});
export const makeAuditQuery = (o: Over<AuditQuery> = {}): AuditQuery => ({
  limit: 100,
  since: null,
  who: null,
  ...o,
});
export const makeAuditResponse = (o: Over<AuditResponse> = {}): AuditResponse => ({
  entries: [makeAuditEntryBody()],
  ...o,
});
export const makeHealthResponse = (o: Over<HealthResponse> = {}): HealthResponse => ({
  status: "ok",
  api: "v1",
  version: "0.0.0",
  configured: true,
  ...o,
});

// --- check ---------------------------------------------------------------------------------------------------
export const makeCheckRequestBody = (o: Over<CheckRequestBody> = {}): CheckRequestBody => ({
  email: ALICE,
  action: "chat",
  resource: makeEntityRefBody({ type: "Hermes::Profile", id: "assistant" }),
  context: {},
  groups: null,
  ...o,
});
export const makeCheckResponse = (o: Over<CheckResponse> = {}): CheckResponse => ({
  allow: true,
  generation: 7,
  policy_ids: ["household-assistant"],
  errors: [],
  ...o,
});

// --- ops -----------------------------------------------------------------------------------------------------
export const makeAssignMembershipOp = (o: Over<AssignMembershipOp> = {}): AssignMembershipOp => ({
  op: "assign_membership",
  member: makeEntityRefBody({ id: BOB }),
  parent: makeEntityRefBody({ type: "Hermes::Role", id: "household" }),
  ...o,
});
export const makeRemoveMembershipOp = (o: Over<RemoveMembershipOp> = {}): RemoveMembershipOp => ({
  op: "remove_membership",
  member: makeEntityRefBody({ id: BOB }),
  parent: makeEntityRefBody({ type: "Hermes::Role", id: "household" }),
  ...o,
});
export const makeUpsertEntityOp = (o: Over<UpsertEntityOp> = {}): UpsertEntityOp => ({
  op: "upsert_entity",
  entity: makeEntityRefBody({ type: "Hermes::Role", id: "household" }),
  attrs: {},
  ...o,
});
export const makeRemoveEntityOp = (o: Over<RemoveEntityOp> = {}): RemoveEntityOp => ({
  op: "remove_entity",
  entity: makeEntityRefBody({ type: "Hermes::Role", id: "household" }),
  ...o,
});
export const makeSetPolicyEnabledOp = (o: Over<SetPolicyEnabledOp> = {}): SetPolicyEnabledOp => ({
  op: "set_policy_enabled",
  id: "household-assistant",
  enabled: false,
  ...o,
});
export const makeRemovePolicyOp = (o: Over<RemovePolicyOp> = {}): RemovePolicyOp => ({
  op: "remove_policy",
  id: "household-assistant",
  ...o,
});
export const makeGrantPolicyOp = (o: Over<GrantPolicyOp> = {}): GrantPolicyOp => ({
  op: "grant_policy",
  effect: "permit",
  principal: makeEntityRefBody({ type: "Hermes::Role", id: "household" }),
  action: "chat",
  resource_type: "Hermes::Profile",
  resource: makeEntityRefBody({ type: "Hermes::Profile", id: "assistant" }),
  ...o,
});
export const makeProvisionUserOp = (o: Over<ProvisionUserOp> = {}): ProvisionUserOp => ({
  op: "provision_user",
  email: BOB,
  name: "Bob Example",
  state: "invited",
  ...o,
});
export const makeSetUserStateOp = (o: Over<SetUserStateOp> = {}): SetUserStateOp => ({
  op: "set_user_state",
  email: BOB,
  state: "disabled",
  ...o,
});
export const makeSetDefaultRolesOp = (o: Over<SetDefaultRolesOp> = {}): SetDefaultRolesOp => ({
  op: "set_default_roles",
  roles: ["household"],
  ...o,
});
export const makeApplyDefaultRolesToAllOp = (
  o: Over<ApplyDefaultRolesToAllOp> = {},
): ApplyDefaultRolesToAllOp => ({
  op: "apply_default_roles_to_all",
  ...o,
});
export const makeUpsertLinkOp = (o: Over<UpsertLinkOp> = {}): UpsertLinkOp => ({
  op: "upsert_link",
  link: makeLinkBody(),
  ...o,
});
export const makeRemoveLinkOp = (o: Over<RemoveLinkOp> = {}): RemoveLinkOp => ({
  op: "remove_link",
  id: "example-app",
  ...o,
});

// --- changes -------------------------------------------------------------------------------------------------
export const makeImpactEntryBody = (o: Over<ImpactEntryBody> = {}): ImpactEntryBody => ({
  principal: BOB,
  action: "chat",
  resource: makeEntityRefBody({ type: "Hermes::Profile", id: "assistant" }),
  before: false,
  after: true,
  ...o,
});
export const makeImpactBody = (o: Over<ImpactBody> = {}): ImpactBody => ({
  evaluated: 12,
  gained: [makeImpactEntryBody()],
  lost: [],
  ...o,
});
export const makePolicyTestBody = (o: Over<PolicyTestBody> = {}): PolicyTestBody => ({
  app: "example-app",
  name: "household can chat",
  expect: "allow",
  passed: true,
  ...o,
});
export const makeChangesPreviewRequest = (o: Over<ChangesPreviewRequest> = {}): ChangesPreviewRequest => ({
  ops: [makeAssignMembershipOp()],
  ...o,
});
export const makeChangesPreviewResponse = (o: Over<ChangesPreviewResponse> = {}): ChangesPreviewResponse => ({
  valid: true,
  generation: 7,
  impact: makeImpactBody(),
  validation: [],
  tests: [makePolicyTestBody()],
  ownership: [],
  ...o,
});
export const makeChangesRequest = (o: Over<ChangesRequest> = {}): ChangesRequest => ({
  ops: [makeAssignMembershipOp()],
  reason: "Give Bob household access",
  expected_generation: 7,
  ...o,
});
export const makeChangesResponse = (o: Over<ChangesResponse> = {}): ChangesResponse => ({
  applied: true,
  published: true,
  generation: 8,
  impact: makeImpactBody(),
  tests: [makePolicyTestBody()],
  ...o,
});

// --- Entra ---------------------------------------------------------------------------------------------------
export const makeEntraGroupBody = (o: Over<EntraGroupBody> = {}): EntraGroupBody => ({
  id: ZERO_UUID,
  name: "Household",
  ...o,
});
export const makeEntraGroupsRequest = (o: Over<EntraGroupsRequest> = {}): EntraGroupsRequest => ({
  display_name: "Alice Example",
  groups: [makeEntraGroupBody()],
  ...o,
});
export const makeEntraGroupsResponse = (o: Over<EntraGroupsResponse> = {}): EntraGroupsResponse => ({
  generation: 8,
  groups: [ZERO_UUID],
  ...o,
});
export const makeEntraSyncUser = (o: Over<EntraSyncUser> = {}): EntraSyncUser => ({
  email: ALICE,
  display_name: "Alice Example",
  groups: [makeEntraGroupBody()],
  ...o,
});
export const makeEntraSyncRequest = (o: Over<EntraSyncRequest> = {}): EntraSyncRequest => ({
  users: [makeEntraSyncUser()],
  ...o,
});
export const makeEntraSyncResponse = (o: Over<EntraSyncResponse> = {}): EntraSyncResponse => ({
  generation: 8,
  users: 1,
  ...o,
});

// --- BFF-only (portal-bff-v1) --------------------------------------------------------------------------------
export const makePortalAppsResponse = (o: Over<PortalAppsResponse> = {}): PortalAppsResponse => ({
  apps: [makeAppLinkBody()],
  stale: false,
  cached_at: null,
  ...o,
});
export const makePortalErrorDetail = (o: Over<PortalErrorDetail> = {}): PortalErrorDetail => ({
  code: "gateway_unreachable",
  message: "The access gateway is unreachable.",
  ...o,
});
export const makePortalErrorBody = (o: Over<PortalErrorDetail> = {}): PortalErrorBody => ({
  error: makePortalErrorDetail(o),
});
export const makePortalSessionInfo = (o: Over<PortalSessionInfo> = {}): PortalSessionInfo => ({
  logout_url: "https://team.example.com/cdn-cgi/access/logout",
  ...o,
});
export const makePortalHealth = (o: Over<PortalHealth> = {}): PortalHealth => ({
  status: "ok",
  version: "0.0.0",
  gateway: "reachable",
  graph_configured: false,
  ...o,
});
export const makePortalSyncRequest = (o: Over<PortalSyncRequest> = {}): PortalSyncRequest => ({
  emails: [],
  ...o,
});
export const makeSyncIssue = (o: Over<SyncIssue> = {}): SyncIssue => ({
  email: BOB,
  reason: "Not found in Entra.",
  ...o,
});
export const makePortalSyncResult = (o: Over<PortalSyncResult> = {}): PortalSyncResult => ({
  synced: 1,
  skipped: [makeSyncIssue()],
  failed: [],
  ...o,
});
export const makePortalSyncStatus = (o: Over<PortalSyncStatus> = {}): PortalSyncStatus => ({
  enabled: true,
  graph_configured: true,
  admin_session: true,
  interval_seconds: 3600,
  last_run_at: AT,
  last_ok_at: AT,
  next_run_at: AT,
  last_error: null,
  ...o,
});
