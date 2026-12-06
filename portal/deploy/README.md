# Portal deploy

Docker compose project `hermes-access-portal`. Today it runs a static placeholder page; the portal build swaps in
the real image. Every secret is injected from 1Password when the container starts; nothing secret lives in the repo.

The container is published on `127.0.0.1` only (`PORTAL_PORT`, default 8790). A shared nginx proxies the public
hostname to it, with Cloudflare Access in front. The portal reaches the Hermes gateway at
`http://host.docker.internal:8642`.

The gateway side (plugin version, `hermes-access-api.yaml`, the same `HERMES_ACCESS_PORTAL_TOKEN` in the Hermes
default profile's secrets, restart) is in the [API deploy checklist](../../docs/api.md#deploy-checklist). Check it
from the host with `curl -s http://127.0.0.1:8642/access/v1/health` (200, `"configured": true`).

> **Warning:** never expose this host or port to the internet without Cloudflare Access in front. The portal trusts
> the `Cf-Access-Jwt-Assertion` header that Access adds.

## First-time setup

```sh
cp portal/deploy/.env.example portal/deploy/.env   # git-ignored
# edit .env: replace the op://<vault>/<item-id>/<field> references and placeholders
./hacdev portal check --resolve    # prints "KEY: ok (N chars)", never a value
./hacdev portal up
./hacdev portal status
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
