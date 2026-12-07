# Portal

The portal is a FastAPI BFF plus a React UI in one image (`ghcr.io/ejlevin1/hermes-access-portal`, code in
[`portal/`](../portal/README.md)). It gives users a landing page of their apps and admins a UI over the
[`/access/v1` API](api.md).

![Landing page](portal/screenshots/landing-light-1440.png)
![Users (admin)](portal/screenshots/users-light-1440.png)
![Change preview (admin)](portal/screenshots/change-preview-light-1440.png)

Dark variants sit next to them in [`docs/portal/screenshots/`](portal/screenshots/) (`*-dark-1440.png`); all use
synthetic data (`alice@example.com`, roles `admin` and `household`).

## Architecture

```
browser -> Cloudflare Access (app "portal" on /, app "admin" on /admin) -> nginx -> portal BFF (:8080)
                                                                                     |  X-Hermes-User-JWT: <the Access JWT>
                                                                                     |  Authorization: Bearer <portal token>
                                                                                     v
                                                                        Hermes gateway  /access/v1/...
```

- Cloudflare Access has two applications with separate audiences (`CF_ACCESS_PORTAL_AUD`, `CF_ACCESS_ADMIN_AUD`);
  nginx forwards `Cf-Access-Jwt-Assertion`.
- **The BFF never authorises.** For every call it sends only `X-Hermes-User-JWT` (that JWT) and the bearer
  `HERMES_ACCESS_PORTAL_TOKEN` to `<HERMES_ACCESS_GATEWAY_URL>/access/v1/...` and returns the plugin's status and JSON
  verbatim. The plugin verifies the JWT and decides (401, 403, 404, 409, 413, 422, 429, 503 all pass through).
- No JWT: `401 jwt_invalid` without a gateway call. Connect error or timeout (5 s): `502 gateway_unreachable`.
- The BFF verifies the JWT locally only to key the links cache and to remember an admin session for the sync (below).

## BFF routes

| BFF route | Plugin route | Notes |
|---|---|---|
| `GET /api/me` | `GET me` | provisions the user on first visit, then a background Entra self-sync |
| `GET /api/me/session` | - (BFF) | `PortalSessionInfo {logout_url}`; needs a verifying portal JWT (401 otherwise) |
| `GET /api/me/apps` | `GET me/apps` | `PortalAppsResponse`; last-good cache, `stale: true` when the gateway is down |
| `GET /admin/api/users`, `users/{email}`, `roles`, `groups`, `policies`, `apps`, `links`, `default-roles` | `GET admin/...` | passthrough |
| `GET /admin/api/audit?since&who&limit` | `GET admin/audit` | passthrough |
| `POST /admin/api/check`, `changes:preview`, `changes` | `POST admin/...` | passthrough, body <= 64 KiB |
| `POST /admin/api/sync/entra` | Graph + `POST admin/sync/entra` | `PortalSyncRequest` -> `PortalSyncResult` |
| `GET /admin/api/sync/status` | - | `PortalSyncStatus` |
| `GET /healthz` | `GET health` (cached 30 s) | `PortalHealth`; no auth, no secrets, 200 even when the gateway is down |

Other `/api/*` and `/admin/api/*` paths answer `404 not_found`. `/assets/*` serves the built files; any other GET
returns `index.html` with a per-response CSP nonce. The BFF's own bodies are described by
`portal/backend/schema/portal-bff-v1.schema.json`.

## Errors and UI states

The UI maps status and error code (`portal/web/src/api/client.ts`) to a state:

| Status / code | UI state |
|---|---|
| network error, 502 (`gateway_unreachable`), 503 (`not_configured`, plugin unavailable), 504 | "access gateway is unreachable" banner and retry |
| 401 (`jwt_invalid`) | sign-in expired |
| 403 `user_disabled` | access disabled |
| 403 `admin_required` | admins only |
| 409 `owned` | locked notice (object managed by another owner) |
| 409 `generation_moved` | change flow re-previews automatically and keeps the reason |
| 422 | request rejected (validation) |
| 429 | too many requests, retry in a minute |
| 404 | not found |

## Environment

Set in `portal/deploy/compose.yml` (anchor `x-portal-env`). Secrets come only from the env file that
`./hacdev portal` resolves: `~/.hermes/hermes-access-portal.env` (mode 0600, `op://` references; override with
`HERMES_ACCESS_PORTAL_ENV` or `--env-file`; a one-release fallback to `portal/deploy/.env` warns). Never put an env
file inside the checkout. A missing required value never crashes the BFF and no secret is logged or returned.

| Variable | Required | Default | Meaning |
|---|---|---|---|
| `HERMES_ACCESS_GATEWAY_URL` | yes | - | Hermes gateway base URL; missing -> `503 not_configured`, `/healthz` `unconfigured` |
| `HERMES_ACCESS_PORTAL_TOKEN` | yes | - | bearer token the plugin expects (secret) |
| `CF_ACCESS_TEAM_DOMAIN` | yes | - | Access team URL, e.g. `https://team.example.com` (JWT keys) |
| `CF_ACCESS_LOGOUT_URL` | no | `<team domain>/cdn-cgi/access/logout` | target of the app bar "Log out" link (`GET /api/me/session`); used only if it starts with `https://` (else ignored with a startup warning); no team domain and no valid override -> no link |
| `CF_ACCESS_PORTAL_AUD` | yes | - | audience of the portal app |
| `CF_ACCESS_ADMIN_AUD` | yes | - | audience of the admin app |
| `ENTRA_TENANT_ID`, `ENTRA_CLIENT_ID`, `ENTRA_CLIENT_SECRET` | no | - | Graph app credentials; any missing -> Entra sync disabled (secret) |
| `PORTAL_STATIC_DIR` | no | `/app/static` | built UI |
| `PORTAL_CACHE_DIR` | no | `/data` | last-good links cache |
| `PORTAL_SYNC_INTERVAL_SECONDS` | no | `21600` | background sync and self-sync interval; `0` = off |
| `PORTAL_GRAPH_BASE_URL` | no | `https://graph.microsoft.com/v1.0` | Graph endpoint |
| `PORTAL_LOGIN_BASE_URL` | no | `https://login.microsoftonline.com` | token endpoint host |
| `PORTAL_LOG_LEVEL` | no | `INFO` | log level |

`PORTAL_PORT` (default 8790) is a compose variable: the host port bound on `127.0.0.1`.

## Entra sync

The portal copies Entra group membership into the plugin (users' groups drive role grants).

- **First sign-in:** `GET /api/me` provisions the user; if Entra is configured the BFF then pushes that user's own groups
  (`POST me/entra-groups`) in the background, and again when the last self-sync is older than the interval.
- **Admin button:** `POST /admin/api/sync/entra` syncs the given emails, or every non-disabled user when none are
  given, in batches of 50, and returns `synced`, `skipped` (`not_in_directory`) and `failed` (`graph_unavailable`).
- **Background sync:** every `PORTAL_SYNC_INTERVAL_SECONDS` (+/- jitter) the same run happens, but **only while an
  admin session is held**: the BFF remembers the latest admin-AUD JWT from a successful admin call, in memory only,
  and drops it 5 minutes before it expires. Without a live session the run is skipped. The reason: the plugin API
  has no unattended credential for admin writes (the portal token cannot act as an admin), so a sync needs a real
  admin's JWT. `GET /admin/api/sync/status` shows `enabled`, `graph_configured`, `admin_session`, last run/ok/next run
  and the last error.

## Last-good links cache and banner

`GET /api/me/apps` stores each successful answer per user under `PORTAL_CACHE_DIR`. If the gateway is unreachable the
BFF answers 200 from that cache with `stale: true` and `cached_at`, and the landing page shows a warning banner
("Showing your last known apps; the access service is restarting", with the last update time). With no cached copy the
error passes through as above. Losing the volume only costs a refresh.

## Image

Built from `portal/Dockerfile` (build context = repo root; every base image pinned by digest): the UI is built in a
Node stage, the BFF's locked runtime dependencies go into a venv, and the runtime stage is `python:3.14-slim`.

- runs as uid 10001, read-only root filesystem; writes only `/tmp` (tmpfs) and `/data` (volume `portal-cache`);
  cap_drop ALL, no-new-privileges;
- listens on `0.0.0.0:8080`; compose publishes `127.0.0.1:${PORTAL_PORT:-8790}`;
- `HEALTHCHECK` runs `python -m hermes_access_portal.healthcheck` (GET `127.0.0.1:8080/healthz`);
- `./hacdev portal up` resolves `ghcr.io/ejlevin1/hermes-access-portal:v<version>` to its `@sha256:` digest and runs
  that digest, so the container is pinned (see [`portal/deploy/README.md`](../portal/deploy/README.md)).

## Release and rollback

The `publish-image` job of `release.yml` runs on `v*` tags (and the manual dispatch with a tag): it builds
`portal/Dockerfile` for linux/arm64 with provenance, pushes `ghcr.io/ejlevin1/hermes-access-portal:<tag>` and prints the
digest in the job summary. Versions come from release-please ([RELEASING.md](RELEASING.md)).

Rollback: `git checkout v<previous>` in the deploy checkout and `./hacdev portal up`; it re-pins that release's image
and keeps the cache volume.
