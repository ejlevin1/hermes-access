# Manifest v1

An app registers itself with a manifest: its Cedar namespace fragment, default policies and policy tests.
JSON Schema: [`schemas/manifest-v1.schema.json`](../schemas/manifest-v1.schema.json). A complete example:
[`examples/manifests/example-app.json`](../examples/manifests/example-app.json). Register with
`hermes-access app register <file>`.

## Fields

| Field | Meaning |
| --- | --- |
| `v` | `1`. |
| `app` | App name, `^[a-z0-9][a-z0-9-]*$` (`example-app`). |
| `namespace` | Cedar namespace, `^[A-Za-z_][A-Za-z0-9_]*$` (`ExampleApp`). |
| `schema` | Cedar schema fragment declaring only `namespace { ... }`. |
| `default_policies` | `[{id, text}]` installed on registration, owned by `app:<app>`. |
| `tests` | `[{name, principal, groups, action, resource, context, expect: allow\|deny}]`. |

Unknown fields are rejected.

## Namespace ownership

- One namespace per app; the namespace `Hermes` is reserved. Two apps cannot share a namespace.
- The fragment may declare only its own namespace and nothing outside it.
- Default policies may mention only `Hermes::` and the app's own namespace.
- The app's entities may have `Hermes::` parents (the example's `Feature in [Hermes::Board]`), but app **actions** are
  not parented under `Hermes::` actions: check the Hermes action first, then the app's own action, and require both
  (reasons in [the spike](spikes/cedar-namespaces.md)).
- Entities the app supplies at request time (`extra_entities`) must be of its namespace and never `Hermes::User`.

## Default policies

Registering installs each default policy once. Afterwards the admin may edit, disable or remove it
(`hermes-access policy ...`); registering again does not overwrite an existing policy, and an id owned by someone
else is a conflict. Removing the app removes the policies it owns. Admin `forbid` policies always win over an
app's `permit`.

## Tests

Each test is a Cedar request with an expected outcome. `principal` is an email, `groups` the token groups (`null` =
unknown), `action` and `resource` are Cedar uids (`ExampleApp::Action::"feature.use"`), `context` string pairs.
Offline validation evaluates the tests against the manifest's own policies; with a store (`policy test`, and before
every change) they run against everything published, so a change that breaks an app's expectations is refused.

## In an app's CI

```sh
uvx hermes-access-cli==X.Y validate manifest access/manifest.json --offline
```

`--offline` needs no store and no config. Exit 0 = valid, 1 = issues printed. Pin `X.Y` to the release you target.
