# Portal deploy

Docker compose project `hermes-access-portal`, running the portal image `ghcr.io/ejlevin1/hermes-access-portal`
(FastAPI BFF + React UI, built from `portal/Dockerfile` and published by the `publish-image` job of `release.yml`).
Every secret is injected from 1Password when the container starts; nothing secret lives in the repo.

## Image, digest pin and cache

`./hacdev portal up` derives the image from the checkout: `ghcr.io/ejlevin1/hermes-access-portal:v<version in
.release-please-manifest.json>`, resolves that tag to `<repo>@sha256:<digest>` (`docker buildx imagetools inspect`),
prints the digest and hands it to compose as `PORTAL_IMAGE`. The running container is therefore pinned by digest, not
by a mutable tag. `--image REF` overrides the reference. If the tag cannot be resolved (not published yet, or the
package is private) it stops with exit 1: make the ghcr package public, or `docker login ghcr.io`.

The image runs as uid 10001 on a read-only root filesystem; it writes only `/tmp` (tmpfs) and `/data`, the named
volume `portal-cache` (the cached Entra links; losing it only costs a re-sync). `./hacdev portal status` lists the
container with its image.

**Rollback:** `git checkout v<previous>` in the deploy checkout, then `./hacdev portal up` (it re-derives and
re-pins that release's image; the cache volume is kept).

The container is published on `127.0.0.1` only (`PORTAL_PORT`, default 8790). A shared nginx proxies the public
hostname to it, with Cloudflare Access in front. The portal reaches the Hermes gateway at
`http://host.docker.internal:8642`.

The gateway side (plugin version, `hermes-access-api.yaml`, the same `HERMES_ACCESS_PORTAL_TOKEN` in the Hermes
default profile's secrets, restart) is in the [API deploy checklist](../../docs/api.md#deploy-checklist). Check it
from the host with `curl -s http://127.0.0.1:8642/access/v1/health` (200, `"configured": true`).

> **Warning:** never expose this host or port to the internet without Cloudflare Access in front. The portal trusts
> the `Cf-Access-Jwt-Assertion` header that Access adds.

## First-time setup

The host env file lives outside the code checkout, next to `hermes-access-control.yaml` and
`hermes-access-api.yaml`: `~/.hermes/hermes-access-portal.env`, where `~` is `$HERMES_REAL_HOME` when set, else the
account home (the same rule as the access config). Deploys move the checkout between tags, so nothing host-specific
lives in it. Every portal subcommand (`check`, `up`, `down`, `status`) takes `--env-file PATH`; without it,
`$HERMES_ACCESS_PORTAL_ENV`, else the default path. The file must be mode 0600 (group/world-readable is refused).

```sh
install -m 600 portal/deploy/.env.example ~/.hermes/hermes-access-portal.env
# edit it: replace the op://<vault>/<item-id>/<field> references and placeholders
./hacdev portal check --resolve    # prints "KEY: ok (N chars)", never a value
./hacdev portal up
./hacdev portal status
```

### Migrating from `portal/deploy/.env`

Earlier releases read `portal/deploy/.env` inside the checkout. For one release it is still used, with a warning,
when the new file is missing (never when the new file exists). Move it once:

```sh
install -m 600 ~/.hermes/deploy/hermes-access/portal/deploy/.env ~/.hermes/hermes-access-portal.env
rm ~/.hermes/deploy/hermes-access/portal/deploy/.env
./hacdev portal check
```

`op` needs access to 1Password. Either use the caller's environment, or point at a file containing
`export OP_SERVICE_ACCOUNT_TOKEN=...` with `--op-token-file PATH` (or `HAC_OP_TOKEN_FILE`). The token is read in
Python and handed to `op` only through its process environment.

`./hacdev portal down` stops the project.

## Shared nginx

```nginx
server {
    listen 443 ssl;
    server_name login.example.com;
    client_max_body_size 1m;

    location / {
        proxy_pass http://host.docker.internal:8790;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header Cf-Access-Jwt-Assertion $http_cf_access_jwt_assertion;
        proxy_set_header Cf-Access-Authenticated-User-Email $http_cf_access_authenticated_user_email;
    }
}
```

## Rotation

After rotating a 1Password item, re-run `./hacdev portal up` (it recreates the container and re-resolves every reference).
