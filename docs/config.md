# Configuration

One YAML file, Settings v1, shared by the client, admin, CLI and plugin. Unknown keys are rejected (`extra: forbid`).
Create one with `hermes-access config init`; check it with `hermes-access config validate` or
`hermes-access validate config <path>`. A complete example:
[`examples/hermes-access-control.example.yaml`](../examples/hermes-access-control.example.yaml).

## Settings

| Key | Default | Meaning |
| --- | --- | --- |
| `v` | `1` | Settings version; a newer value is an error. |
| `store.path` | required | The admin's SQLite database (only the admin and CLI open it; clients never do). |
| `snapshot.sinks` | required, at least one | Where `publish` writes: `[{kind: file, path}]`. |
| `snapshot.source` | required | Where clients read: `{kind: file, path}`. Normally one of the sinks. |
| `inventory.hermes_home` | `~/.hermes` | The Hermes install whose `profiles/` and `kanban/boards/` `sync` inventories. |
| `tools.profiles` | `[]` | Hermes profiles that get the plugin's agent tools (see [plugin.md](plugin.md)). |
| `audit.log_denials` | `sample` | Client denial logging: `none`, `sample` or `all`. |

`kind` selects the location type. `file` is implemented. `redis` is reserved (it parses, no adapter ships in 0.1) and
takes `url_env` (the NAME of an environment variable that holds the URL) and an optional `key`.

## Search order

`from_config(path=None, app=...)` and the CLI look for the file in this order and use the first that applies:

1. an explicit path (`from_config(path)`, `hermes-access --config <path>`);
2. `HERMES_ACCESS_CONFIG`;
3. `$HERMES_REAL_HOME/.hermes/hermes-access-control.yaml`;
4. `<pwd home>/.hermes/hermes-access-control.yaml`.

An explicit path or `HERMES_ACCESS_CONFIG` is the only candidate when set (no fallthrough). `from_config` is the only
place the client reads the environment.

## Path rules

- **Relative paths** resolve against the directory of the config FILE, not the working directory
  (`store.path: ./data/access.db` next to `~/.hermes/hermes-access-control.yaml` is `~/.hermes/data/access.db`).
- **`~`** expands to `HERMES_REAL_HOME` when set, else the pwd home. Hermes may run apps with a profile-scoped
  `HOME`; `HERMES_REAL_HOME` points at the real one.
- Write no absolute machine paths in files you share.

## The API config: `hermes-access-api.yaml`

The [HTTP API](api.md) has its own file, so the access config schema stays unchanged for older clients. Example:
[`examples/hermes-access-api.example.yaml`](../examples/hermes-access-api.example.yaml). Check it with
`hermes-access config validate-api [PATH]`. The file is `$HERMES_ACCESS_API_CONFIG` or, when unset,
`hermes-access-api.yaml` next to the resolved access config. Missing or `enabled: false` means no routes. A change
needs a gateway restart.

| Key | Default | Meaning |
| --- | --- | --- |
| `v` | `1` | Version. |
| `enabled` | `false` | Serve the routes. Requires `cf_access`. |
| `token_env` | `HERMES_ACCESS_PORTAL_TOKEN` | The NAME of the secret holding the portal token. |
| `cf_access.team_domain` | required | `https://<team>.cloudflareaccess.com` (JWT `iss` and JWKS host). |
| `cf_access.portal_aud` / `admin_aud` | required | AUD tags of the portal and admin applications. |
| `cf_access.jwks_ttl_seconds` | `3600` | JWKS cache lifetime (60 to 86400). |
| `limits.max_body_bytes` | `65536` | Request body cap (1024 to 1048576). |
| `limits.per_user_per_minute` | `60` | Per-user rate limit. |
| `limits.failed_auth_per_minute` | `20` | Failed-authentication limit. |

The **portal token is never written in a file**: it is read at request time from the Hermes secret source (the
request's secret scope inside Hermes, the process environment outside it) under the name in `token_env`. The file
is mode 0600 like the others.

## Permissions and secrets

- The config file, the store and the published snapshot are mode **0600**. `config init` writes 0600;
  `validate config` and `doctor` report any other mode.
- The file holds no secrets. Anything secret (a future Redis URL) is named by an environment variable
  (`url_env`) and read from the environment only; never put a value in the file.
