# Manifest v2

Manifest v2 is additive: all [v1](manifest-v1.md) fields plus the roles an app needs and its launcher link. Manifest
v1 files are still accepted unchanged. JSON Schema: [`schemas/manifest-v2.schema.json`](../schemas/manifest-v2.schema.json).
Example: [`examples/manifests/example-app-v2.json`](../examples/manifests/example-app-v2.json). Register with
`hermes-access app register <file>`.

## New fields

| Field | Meaning |
| --- | --- |
| `v` | `2`. |
| `roles` | `[{id, description?, parents?}]`: roles created on registration, owned by `app:<app>`. `id` matches `^[A-Za-z0-9][A-Za-z0-9_.:-]*$`. |
| `launcher` | `{title, url, icon?, description?, roles?}`: the app's landing link, id = the app name, owned by `app:<app>`. `url` starts with `http://`, `https://` or `/`. Empty `roles` = every active user. |

All v1 fields (`app`, `namespace`, `schema`, `default_policies`, `tests`) keep their meaning. Unknown fields are
rejected.

## Ownership

Registering creates the roles and the link under `app:<app>` and removing the app removes them. A role or link id
already owned by someone else makes registration fail (`OwnershipError`). Admins may still add users and groups to
an app role; those edges are admin-owned. See [ownership.md](ownership.md).
