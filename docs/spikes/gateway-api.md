# Spike: serving `/access/v1` from a Hermes plugin

Facts read from the Hermes source (gateway `api_server` platform, plugin manager, secret scope) that the
`/access/v1` API relies on. Source references are file + function names of the Hermes repository.

## a. Routes on the gateway

- A plugin calls `ctx.register_platform_handler("api_server", factory)`. The factory is `factory(app, adapter)`
  and receives the API server's aiohttp `web.Application`.
- `APIServerAdapter.connect()` (api_server platform adapter) calls `_wire_plugin_handlers(self._app)` right
  before `AppRunner.setup()` freezes the router. A plugin loaded later is re-wired, but `add_route` on a frozen
  router raises (logged, recorded as wired). **New or changed routes need a gateway restart.**
- With `gateway.multiplex_profiles: true` only the DEFAULT profile owns the listener (api_server and webhook are
  shared-listener mirror platforms; secondary profiles get no api_server adapter). `_wire_plugin_handlers` reads
  the plugin manager of the home active at connect, which is the default profile. **A plugin enabled only for a
  named profile never has its factory called: enable it in the default profile.** Agent tools stay gated by
  `tools.profiles`.
- Factory routes are un-prefixed: `/access/v1/...`. `/p/<profile>/access/...` falls to
  `_handle_profile_ingress` and answers 404, so the plugin adds no `/p/{profile}` mirrors.
- The app's middlewares (config guard, `/p/` prefix scoping, CORS, body limit, security headers) wrap plugin
  routes too. An un-prefixed request runs in the DEFAULT profile's runtime and secret scope.
- API-server auth is per handler (`_require_auth`, `API_SERVER_KEY`): plugin routes get none and authenticate
  themselves (portal token + Cloudflare Access JWT).
- Docker reaches the gateway at `http://host.docker.internal:8642`.

Resulting path: `http://<gateway>:8642/access/v1/<route>`.

## b. Secrets

- Secrets are per profile (`secrets.onepassword.env` in the profile's `config.yaml`, and `.env`).
- In a request on the un-prefixed path the plugin reads
  `agent.secret_scope.get_secret("HERMES_ACCESS_PORTAL_TOKEN")` (lazy import inside the adapter). Under
  multiplexing it raises `UnscopedSecretError` outside a scope; the adapter treats that as "not configured".
- Outside Hermes (`agent` not importable) the composition root falls back to the process environment.
- Read per request; never logged, never returned. The deploy maps the secret in the default profile's secret
  source (launch-home values apply after a gateway restart).

## c. Cloudflare Access JWT

Verified as kanban-tasks verifies `Cf-Access-Jwt-Assertion` (stdlib + `cryptography`, no PyJWT):

- three base64url segments; header `alg` MUST be `RS256`; token at most 8 KiB;
- JWKS from `<team>/cdn-cgi/access/certs` (RSA keys only, at most 10, `kid`/`n`/`e`), process cache with TTL
  (default 3600 s, 60..86400); refetch for an unknown `kid` only when the cache is at least 60 s old;
- signature: `rsa.RSAPublicNumbers(e, n).public_key().verify(sig, signing_input, PKCS1v15(), SHA256())`;
- then `iss == team`, `aud` (string or list) intersects the allowed AUDs, `exp` (+60 s leeway) required,
  `nbf`/`iat` not in the future, `email` claim required (at most 254 chars, no control characters);
- keys unfetchable is not the same as invalid: 503 `auth_unavailable`, not 401.

The Hermes runtime ships `cryptography` 50.x and `aiohttp` 3.14; the plugin uses both and lists neither in
`plugin.yaml` `python_dependencies`.
