# HTTP API `/access/v1`

A JSON API for the login portal, served by the Hermes plugin on the Hermes gateway. It reads and changes the same
store as the CLI, through the admin (the only writer). Every request and response body is a pydantic model in
`hermes_access_client.domain.access_api*` (all `extra="forbid"`); the JSON Schema of all of them, from which the
portal's TypeScript client is generated, is
[`schemas/access-api-v1.schema.json`](../schemas/access-api-v1.schema.json).

## Reaching it

- **Base path:** `/access/v1`, un-prefixed. Never `/p/<profile>/access/v1`: the routes are added to the gateway
  `api_server` application, not to a profile.
- **Listener:** the gateway's API server, normally port 8642. From a Docker container use
  `http://host.docker.internal:8642/access/v1`.
- **Default profile required.** In the multiplexed gateway only the DEFAULT profile's plugin factories are wired (it
  owns the one listener), so the plugin must be **enabled in the default profile**. The agent tools stay gated by
  `tools.profiles` ([plugin.md](plugin.md)); the API does not depend on that list.
- **Restart rule.** Routes are registered while the gateway builds its application, before the router freezes. A
  new or changed [`hermes-access-api.yaml`](config.md#the-api-config-hermes-access-apiyaml) takes effect only after
  a **gateway restart**. A missing or disabled file means no routes (one log line).
- Hermes puts **no authentication** in front of these routes: every handler authenticates by itself.

Background: [spikes/gateway-api.md](spikes/gateway-api.md).

## Deploy checklist

What the gateway host needs for `GET http://127.0.0.1:8642/access/v1/health` to answer 200. Before v0.1.5 the
plugin's production composition root never wired the API, so no release before it serves these routes, whatever the
config says.

1. **Plugin v0.1.5 or later**, enabled in the **default profile** (the one that owns the listener).
2. **The access config resolves in the gateway process**: `$HERMES_ACCESS_CONFIG`, else
   `$HERMES_REAL_HOME/.hermes/hermes-access-control.yaml`, else `<pwd home>/.hermes/hermes-access-control.yaml`
   ([config.md](config.md)). It is needed even with `$HERMES_ACCESS_API_CONFIG` set: the routes read its store.
3. **The API config** `hermes-access-api.yaml`, in the same directory as the access config (or at
   `$HERMES_ACCESS_API_CONFIG`), mode 0600, with at least:

   ```yaml
   v: 1
   enabled: true
   cf_access:
     team_domain: https://<team>.cloudflareaccess.com
     portal_aud: <AUD tag of the portal Access application>
     admin_aud: <AUD tag of the admin Access application>
   ```

   Check it with `hermes-access config validate-api`. A missing file or `enabled: false` means no routes (404); an
   invalid file logs one warning and also means no routes.
4. **A gateway restart** after any change to the plugin or either file.
5. **The portal token** in the default profile's secret source (its `secrets.onepassword.env` mapping or `.env`)
   under the name in `token_env` (default `HERMES_ACCESS_PORTAL_TOKEN`), with the same value as the portal's
   `HERMES_ACCESS_PORTAL_TOKEN` (an op:// reference in the portal's host env file
   `~/.hermes/hermes-access-portal.env`, see [portal deploy](../portal/deploy/README.md)). Health answers 200
   without it but reports `"configured": false`, and every other route answers 503 `not_configured`.
6. **Outbound HTTPS** from the gateway to `<team_domain>/cdn-cgi/access/certs` (the signing keys). Health does
   not need it; without it every authenticated route answers 503 `auth_unavailable`.

The gateway log has one `hermes-access:` line about the API at startup: `/access/v1 API registered`, `/access/v1 API
is not configured or disabled`, or `/access/v1 API not registered for profile ...: <reason>`. Health's `version`
is the installed `hermes-access-plugin` distribution's version (`0.0.0+unknown` when only the plugin directory is
installed).

## Credentials

Every route except `GET health` needs both:

| Header | Value | Checked |
| --- | --- | --- |
| `Authorization: Bearer <portal token>` | The shared secret between the portal and the plugin. | SHA-256 digests compared in constant time. The token is read from the Hermes secret source under the name `token_env` names; when absent: 503 `not_configured`. |
| `X-Hermes-User-JWT: <Cloudflare Access JWT>` | The signed-in user's token. | Signature against the team's JWKS (cached `jwks_ttl_seconds`), `iss` = the team domain, `aud` contains the portal or admin AUD, not expired. |

The identity is the JWT's `email`, lower-cased. `/access/v1/admin/...` requires the **admin AUD** in `aud`
(otherwise 403 `admin_required`); every other route accepts the portal or the admin AUD.

Order per request: body cap, portal token, JWT, rate limits.

## Routes

`GET` routes take no body. `{email}` is a lower-case email. Models are in
[`schemas/access-api-v1.schema.json`](../schemas/access-api-v1.schema.json).

| Method and path | Auth | Request model | Response model |
| --- | --- | --- | --- |
| `GET health` | none | | `HealthResponse` `{status, api: "v1", version, configured}`; no secrets or counts |
| `GET me` | portal or admin | | `MeResponse` `{email, name, state, roles, groups, first_seen, last_seen, provisioned}`; **provisions the user on the first visit**; a disabled user gets 403 `user_disabled` |
| `GET me/apps` | portal or admin | | `MyAppsResponse` (the `AppLinkBody` links this user may see) |
| `POST me/entra-groups` | portal or admin | `EntraGroupsRequest` `{display_name?, groups: [{id, name}]}` | `EntraGroupsResponse`; changes the caller only |
| `GET admin/users` | admin | | `UsersResponse` (`UserBody`) |
| `GET admin/users/{email}` | admin | | `UserBody` |
| `GET admin/roles` | admin | | `RolesResponse` (`RoleBody`) |
| `GET admin/groups` | admin | | `GroupsResponse` (`GroupBody`) |
| `GET admin/policies` | admin | | `PoliciesResponse` (`PolicyBody`) |
| `GET admin/apps` | admin | | `AppsResponse` (`AppBody`) |
| `GET admin/links` | admin | | `LinksResponse` (`StoredLinkBody`) |
| `GET admin/default-roles` | admin | | `DefaultRolesResponse` |
| `GET admin/audit?since&who&limit` | admin | `AuditQuery` (query string) | `AuditResponse` (`AuditEntryBody`; rows carry `via`) |
| `POST admin/check` | admin | `CheckRequestBody` | `CheckResponse` |
| `POST admin/changes:preview` | admin | `ChangesPreviewRequest` `{ops}` | `ChangesPreviewResponse`: impact (`ImpactBody`), validation (`IssueBody`, `PolicyTestBody`), ownership errors, generation. Writes nothing. |
| `POST admin/changes` | admin | `ChangesRequest` `{ops, reason (non-empty), expected_generation}` | `ChangesResponse` |
| `POST admin/sync/entra` | admin | `EntraSyncRequest` `{users: [{email, display_name?, groups}]}` | `EntraSyncResponse` |

### Ops

`ops` is a list of tagged ops. The API allows only these; any other op is 422 `op_not_allowed`:

| Op model | Effect |
| --- | --- |
| `AssignMembershipOp`, `RemoveMembershipOp` | Add or remove a membership edge. |
| `UpsertEntityOp`, `RemoveEntityOp` | Create, change or delete a Role or Group. |
| `SetPolicyEnabledOp`, `RemovePolicyOp` | Enable/disable or delete a stored policy. |
| `GrantPolicyOp` | One permit/forbid statement from a form ([ownership.md](ownership.md#grants)). |
| `ProvisionUserOp`, `SetUserStateOp` | Create an `invited` user; set `invited`, `active` or `disabled`. |
| `SetDefaultRolesOp`, `ApplyDefaultRolesToAllOp` | Edit the Default roles; apply them to every non-disabled user. |
| `UpsertLinkOp`, `RemoveLinkOp` | Landing links. |

`POST admin/changes` is optimistic: `expected_generation` must equal the current store generation (else 409
`generation_moved`; preview again). Every op goes through impact reporting and the audit log, with the actor
(`web`, portal) and the reason. Ownership rules apply ([ownership.md](ownership.md)); the API never overrides them.

## Errors

Every error is `{"error": {"code": "...", "message": "..."}}` (`ErrorBody`). Messages carry no secrets or internals.

| Status | `code` | When |
| --- | --- | --- |
| 401 | `token_invalid` | Portal token missing or wrong. |
| 401 | `jwt_invalid` | JWT missing, bad signature, unknown `kid` (after a fresh key fetch), wrong `iss` or `aud`, expired. |
| 403 | `admin_required` | `admin/...` without the admin AUD. |
| 403 | `user_disabled` | The user's state is `disabled`. |
| 404 | `not_found` | Unknown user, entity or route object. |
| 409 | `generation_moved` | `expected_generation` is stale. |
| 409 | `owned` | The change touches an object another owner manages (`OwnershipError`). |
| 409 | `conflict` | Any other conflict with the stored state. |
| 413 | `body_too_large` | Body over `limits.max_body_bytes`. |
| 422 | `validation` | Malformed body, failed validation or a failing policy test. |
| 422 | `op_not_allowed` | An op the API does not expose. |
| 429 | `rate_limited` | A per-user or failed-authentication limit was hit. |
| 503 | `auth_unavailable` | The JWKS cannot be fetched. |
| 503 | `not_configured` | The portal token is absent from the secret source. |
| 500 | `internal` | Unexpected error; details only in the Hermes log. |

## Limits

Set in `limits` of the API config; counters are in memory (per gateway process, reset on restart).

| Limit | Default | Meaning |
| --- | --- | --- |
| `max_body_bytes` | 65536 (1024 to 1048576) | Larger bodies are rejected with 413. |
| `per_user_per_minute` | 60 | Requests per verified user in a sliding minute. |
| `failed_auth_per_minute` | 20 | Failed authentications per client (token) or per JWT in a sliding minute. |

There are no CORS headers: the portal's backend is the only caller, never a browser.
