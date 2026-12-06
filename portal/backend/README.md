# hermes-access-portal (BFF)

FastAPI backend-for-frontend of the hermes-access portal. It forwards the caller's Cloudflare Access JWT
(`X-Hermes-User-JWT`) and the portal token to the plugin's `/access/v1` API and returns its replies verbatim;
it never authorises on its own. Not published to PyPI: it ships inside the portal container image.

- Run: `python -m hermes_access_portal` (uvicorn on 0.0.0.0:8080).
- Health probe: `python -m hermes_access_portal.healthcheck`.
- Schema: `python -m hermes_access_portal.schema > portal/backend/schema/portal-bff-v1.schema.json`.
