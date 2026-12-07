# hermes-access portal

The portal is the browser front end of hermes-access: a landing page with the apps a user may open, and an admin UI
(users, roles, policies, links, audit, change preview). It is one image, `ghcr.io/ejlevin1/hermes-access-portal`:
a FastAPI backend-for-frontend (BFF) that also serves the built React UI. The BFF never authorises; the plugin's
`/access/v1` API does. See [docs/portal.md](../docs/portal.md) for the architecture, routes, env vars and operations.

## Layout

| Path | What |
|---|---|
| `backend/` | Python package `hermes_access_portal` (`domain/`, `ports.py`, `services/`, `adapters/`, `api/`, `app.py`) and its tests |
| `backend/schema/` | `portal-bff-v1.schema.json`, the JSON Schema of the BFF's own bodies (`PortalAppsResponse`, `PortalSyncResult`, ...) |
| `web/` | React + MUI UI (Vite, TypeScript, Vitest, Playwright) |
| `deploy/` | `compose.yml`, `.env.example`, `README.md` (see there for `./hacdev portal up`) |
| `Dockerfile` | Multi-stage image build; context is the repo root (`docker build -f portal/Dockerfile .`) |

## Local development

```sh
# BFF on 0.0.0.0:8080 (needs the gateway URL + token; without them it answers 503 not_configured)
export HERMES_ACCESS_GATEWAY_URL=http://127.0.0.1:8642 HERMES_ACCESS_PORTAL_TOKEN=<token>
export CF_ACCESS_TEAM_DOMAIN=https://team.example.com CF_ACCESS_PORTAL_AUD=<aud> CF_ACCESS_ADMIN_AUD=<aud>
uv run python -m hermes_access_portal
# optional: CF_ACCESS_LOGOUT_URL=https://... overrides the "Log out" link (default <team domain>/cdn-cgi/access/logout;
# non-https values are ignored with a startup warning)

# UI dev server (Vite)
npm --prefix portal/web run dev
```

The BFF only accepts a Cloudflare Access JWT (`Cf-Access-Jwt-Assertion`), so for UI work against a real BFF use the
fake gateway, certificates and Entra of the browser suite (`portal/backend/tests/e2e_support/run_bff.py`), or build the
UI (`npm --prefix portal/web run build`) and point `PORTAL_STATIC_DIR` at `portal/web/dist`. Vite's dev server has no
`/api` proxy configured.

## Tests

```sh
uv run --locked pytest portal/backend/tests     # BFF: unit, API and e2e-support tests (no network)
npm --prefix portal/web run check               # gen:api, typecheck, eslint, prettier, vitest
npm --prefix portal/web run browser-suite       # Playwright against the real BFF with a fake gateway
```

## Regenerating generated files

The TypeScript wire types in `web/src/api/generated/` come from `schemas/access-api-v1.schema.json` and
`portal/backend/schema/portal-bff-v1.schema.json`:

```sh
npm --prefix portal/web run gen:api             # write; add `-- --check` to only verify
uv run python -m hermes_access_portal.schema > portal/backend/schema/portal-bff-v1.schema.json
```
