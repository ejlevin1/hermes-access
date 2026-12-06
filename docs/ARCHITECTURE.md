# Architecture

hermes-access separates **deciding** (fast, read-only, embedded in every app) from **changing** (one writer with
validation, tests and audit). The two meet at one file, the published [snapshot](snapshot-v1.md).

## Roles (PEP / PDP / PIP / PAP)

| Role | Who |
| --- | --- |
| PEP (enforces) | The Hermes app: it asks and obeys the answer. |
| PDP (decides) | `hermes-access-client`: `AccessClient` evaluates Cedar policies in-process. |
| PIP (facts) | The store (roles, memberships, attributes, inventory) published as snapshot entities, plus the verified identity (email and group ids from the token). Apps never supply user facts. |
| PAP (administers) | `hermes-access-admin`, driven by `hermes-access-cli` and the plugin. |

## Packages and dependency direction

```text
hermes-access-cli ──┐
                    ├──> hermes-access-admin ──> hermes-access-client
plugin/ ────────────┘
```

The client never imports admin, CLI or the plugin (import-linter enforces it). Models and schemas (snapshot, manifest,
settings, the bundled `Hermes::` Cedar schema, the JSON Schemas in [`schemas/`](../schemas/)) live only in the client.
Each package is `domain/` (pydantic at parse edges, frozen slots dataclasses on the hot path), `services/` (ports
only), `ports.py`, `adapters/` (all I/O) and `app.py` (composition root, the only place that reads config or
environment).

## Ports and adapters

| Port | Package | Adapter now | Later |
| --- | --- | --- | --- |
| `SnapshotSource` (`current`, `health`) | client | `FileSnapshotSource` (reloads when the file's mtime/inode/size change; keeps the last good snapshot on error) | `RedisSnapshotSource` |
| `SnapshotSink` (`publish`, `status`) | admin | `FileSnapshotSink` (atomic temp+fsync+rename, 0600) | `RedisSnapshotSink` |
| `PolicyEngine` (`load`, `decide`, `validate`) | client | `CedarEngine` (cedarpy) | |
| `GroupSource` (`groups_for(token, exp)`) | client | `CfAccessIdentityGroups` (Cloudflare Access identity endpoint; cached per token hash for at most 600 s or the token's `exp`, failures 30 s) | |
| `ConfigSource` (`load`) | client | `YamlConfigSource` | |
| `Clock` (`now`) | client | `SystemClock` | |
| `AccessRepository` | admin | `SqliteAccessRepository` (WAL, one audited transaction per change, schema-version guard, 0600) | |
| `HermesInventory` | admin | `FsHermesInventory` (profiles and boards under the Hermes home) | |

The Redis pair is reserved: `snapshot.sinks`/`snapshot.source` already accept `kind: redis` in the schema, but no
adapter ships in 0.1 (see [snapshot-v1.md](snapshot-v1.md#future-redis-layout)). Every source/sink must pass the shared
contract kit in the client's tests.

## Users, ownership and the portal

Beyond the snapshot, the admin owns users (state, first/last seen), Default roles, landing links and an owner on every
role, policy, link and edge; see [ownership.md](ownership.md). The plugin also serves the portal's HTTP API
([api.md](api.md)) through the same admin, the only writer. The snapshot v1 shape does not change: disabled users are
simply left out of it.

The portal is a separate container (`portal/`, image `ghcr.io/ejlevin1/hermes-access-portal`): a FastAPI BFF that
serves the React UI and forwards each request, with the user's Cloudflare Access JWT and a portal token, to the
plugin's `/access/v1`; it never authorises itself. See [portal.md](portal.md).

```
browser -> Cloudflare Access -> nginx -> portal BFF -> /access/v1 (plugin on the Hermes gateway) -> admin
```

## The hot path

`AccessClient.is_authorized` and `allowed` run entirely in memory:

1. `SnapshotSource.current()` is one `stat` of the snapshot file; the file is re-read only when it changed.
2. A new generation is compiled once (policies, schema, entities) and the decision cache is dropped.
3. Roles come from `roles_index` / `group_roles`, never from Cedar.
4. A decision is cached per (principal, groups, action, resource, context, extra entities); `allowed()` is memoised
   per user and generation.

Measured by the perf tests (`uv run pytest -m perf packages/hermes-access-client/tests/perf -s`, one laptop run):

| Operation | Measured | Target (test bound) |
| --- | --- | --- |
| role check | 0.32 us mean | <= 5 us mean |
| cached decision | 0.51 us mean | <= 5 us mean |
| uncached decision, groups stored | 31.8 us p99 | <= 100 us p99 |
| uncached decision, groups from the token | 72.8 us p99 | <= 100 us p99 |

`groups=None` means the token's groups are UNKNOWN: the request is evaluated without group parents and is denied
with reason `groups-unknown` when any enabled forbid mentions `Hermes::Group`.

## Data flow: change -> publish -> check

1. An operator (CLI) or an agent (plugin) submits a `ChangeSet` to `AdminApi.apply` with a reason and an actor.
2. The admin validates it against the bundled schema, runs the apps' policy tests, and computes an **impact report**
   (who gains or loses which decision). `--dry-run` stops here. A failing test refuses the write.
3. The repository applies the change in one transaction, bumps the `generation` and writes the audit entry.
4. The admin syncs the inventory and publishes a snapshot to every sink (a failed publish leaves the change committed;
   the next publish retries; `doctor` reports a stale snapshot).
5. Apps' clients see the new file on their next call, compile it and answer checks against the new generation.

An unknown snapshot `v`, or a corrupt file, never replaces the last good snapshot; with none loaded every check is
denied. See [SECURITY.md](SECURITY.md).
