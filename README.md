# hermes-access

Shared role- and attribute-based access control (RBAC + ABAC) for apps built on [Hermes Agent](https://github.com/NousResearch/hermes-agent).

One place answers "who may see or use which agent profiles, boards and app features", for every Hermes app on a host.
Policies are [Cedar](https://www.cedarpolicy.com/); decisions are made in-process from a published snapshot.

| Part | What it is |
| --- | --- |
| [`hermes-access-client`](packages/hermes-access-client/README.md) | Read-only package apps embed to make decisions (microseconds, no network). |
| [`hermes-access-admin`](packages/hermes-access-admin/README.md) | The only writer: SQLite store, validation, policy tests, impact reports, publishing, audit. |
| [`hermes-access-cli`](packages/hermes-access-cli/README.md) | The `hermes-access` command for operators and CI. |
| [`plugin/`](docs/plugin.md) | Headless Hermes plugin with opt-in agent tools for management. |

All packages share one version, released through release-please: see [docs/RELEASING.md](docs/RELEASING.md).

## Quick start

```sh
uv tool install hermes-access-cli
hermes-access config init                   # writes ~/.hermes/hermes-access-control.yaml (0600, relative paths)
hermes-access sync                          # inventory profiles and boards from the Hermes home
hermes-access user assign alice@example.com --role household --reason "family"
hermes-access policy add household-view --file household.cedar --dry-run   # impact + policy tests, writes nothing
hermes-access policy add household-view --file household.cedar --reason "household may view its profile"
hermes-access check alice@example.com profile.view profile:household       # allow
```

`household.cedar` holds one statement:
`permit(principal in Hermes::Role::"household", action == Hermes::Action::"profile.view", resource == Hermes::Profile::"household");`
Every applied change republishes the snapshot (`hermes-access publish` forces it).

`--dry-run` reports the impact and runs the apps' policy tests but writes nothing. Every write is audited
(`hermes-access audit`). `hermes-access doctor` checks the whole setup.

## Embed the client in an app

```python
from hermes_access_client import ActionRef, EntityRef, Request, from_config

access = from_config(app="example-app")  # the only place that reads the environment
groups = frozenset({"local:staff"})  # verified group ids of the caller (None = unknown)

# Roles (no Cedar): from the store's role index plus the groups of the verified token.
if access.has_role("alice@example.com", groups, "household"):
    ...

# One decision (principal = the user's email). `groups=None` means UNKNOWN (never guess); see docs/ARCHITECTURE.md.
decision = access.is_authorized(
    Request(
        principal="alice@example.com",
        groups=groups,
        action=ActionRef("Hermes", "profile.view"),
        resource=EntityRef("Hermes::Profile", "household"),
        context={"client": "web", "app": "example-app"},
    )
)
if not decision.allow:
    raise PermissionError(decision.reasons)

# Everything of one type the user may do (memoised per user and snapshot generation).
profiles = access.allowed("alice@example.com", groups, ActionRef("Hermes", "profile.view"), "Hermes::Profile")
```

An app that registers a [manifest](docs/manifest-v1.md) adds its own namespace (`ExampleApp`) and actions; check the
Hermes action first, then the app's own (see [the spike](docs/spikes/cedar-namespaces.md)).

## Documentation

- [Architecture](docs/ARCHITECTURE.md): roles, packages, ports and adapters, the hot path, data flow.
- [Snapshot v1](docs/snapshot-v1.md) and [Manifest v1](docs/manifest-v1.md): the two file formats
  (JSON Schemas in [`schemas/`](schemas/)).
- [HTTP API](docs/api.md) for the login portal, and [ownership, users and Default roles](docs/ownership.md).
- [Portal](docs/portal.md) ([`portal/`](portal/README.md)): the browser landing page and admin UI (FastAPI BFF + React).
- [Manifest v2](docs/manifest-v2.md): roles and a launcher link (v1 still accepted).
- [Config](docs/config.md): every setting, search order, path rules.
- [CLI](docs/cli.md) and [plugin](docs/plugin.md) reference.
- [Security model](docs/SECURITY.md) and how to report a vulnerability.
- [Releasing](docs/RELEASING.md): how release-please cuts versions, tags and CHANGELOG.md.
- Examples: [config](examples/hermes-access-control.example.yaml), [manifest](examples/manifests/example-app.json).
- [Contributing](CONTRIBUTING.md) and the repo rules in [`AGENTS.md`](AGENTS.md).

Status: early development (0.1).

## Development

```sh
uv sync --all-packages
uv run pytest -q
./hacdev --help        # repo tooling (tools/ project)
```

License: MIT.
