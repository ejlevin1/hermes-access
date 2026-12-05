# Snapshot v1

The snapshot is the only thing clients read. The admin writes it (atomically, mode 0600) to every configured sink;
clients load it from the configured source. It is validated with `extra="forbid"`: unknown fields are an error.
JSON Schema: [`schemas/snapshot-v1.schema.json`](../schemas/snapshot-v1.schema.json) (generated from the client's
models). Validate a file with `hermes-access validate snapshot <path>`.

## Fields

| Field | Type | Meaning |
| --- | --- | --- |
| `v` | `1` | Format version. |
| `generation` | int >= 0 | Bumped by every committed change; clients drop caches when it changes. |
| `published_at` | timezone-aware datetime | When the snapshot was written (client `health().age_s` counts from here). |
| `schema` | string | Merged Cedar schema text: the bundled `Hermes::` schema plus every registered app fragment. |
| `policies` | `[{id, text}]` | The **enabled** policies only (disabled ones stay in the store). |
| `entities` | Cedar JSON entities | `{uid: {type, id}, attrs, parents}`: users, groups, roles, profiles, boards. |
| `roles_index` | `{email: [role]}` | Per user, the transitive closure of roles (through groups and role parents). |
| `group_roles` | `{group_id: [role]}` | Per group, the closure of roles. Used with a token's group ids. |
| `apps` | `[{name, namespace}]` | Registered apps and their Cedar namespaces. |

Ids: User = lower-case email; Group = Entra GUID or `local:<name>`; Role = name; Profile = directory name under
`<hermes_home>/profiles` plus `default`; Board = directory name under `<hermes_home>/kanban/boards`.

`roles_of(email, groups)` is answered from `roles_index[email]` united with `group_roles[g]` for each token group,
without evaluating Cedar. `has_role` builds on it.

## Compatibility rule

A reader accepts `v` up to the version it knows. A **newer** `v` (or any document that does not validate) is an error,
and the client **keeps the last good snapshot** and records the error in `health().last_error`. With no good snapshot
loaded, every check is denied (reason `no-snapshot`). Never edit the file by hand: publish again instead.

## Future: Redis layout

Not shipped in 0.1 (`kind: redis` parses in the settings but has no adapter). The planned layout stores per-user
data so a client reads only what it needs, with the URL taken from the environment variable named by `url_env`:

```text
hermes-access:snapshot            generation, schema, policies, apps (shared)
hermes-access:user:<email>        that user's entities and role closure
hermes-access:group:<group_id>    that group's role closure
```

A publish would write the user and group keys first and the generation key last, so a reader never sees a new
generation without its data. The file format above stays the interchange format.
