# Security

## Model

- **Deny by default.** No matching `permit` means deny; an explicit `forbid` beats any `permit`, in any namespace.
- **User facts come only from the store and the verified identity.** Roles, group memberships and attributes are
  published by the admin; group ids come from a verified identity token. A calling app cannot supply them
  (`extra_entities` may not contain `Hermes::User`, nor entities of another namespace: `ForbiddenEntityError`).
- **Unknown groups fail closed.** `groups=None` evaluates without group parents and is denied (`groups-unknown`) when
  an enabled forbid mentions `Hermes::Group`.
- **One writer.** Only the admin (through the CLI or the plugin) changes the store. Every change is validated, runs
  the apps' policy tests, reports its impact and is audited with actor and reason.
- **Fail closed on bad data.** An unknown snapshot `v`, a corrupt file or a policy set that does not compile never
  replaces the last good snapshot; with none loaded, or one that does not compile, every check is denied.
- **Clients are read-only.** They never open the store; the snapshot file is the whole interface.
- **Files.** Config, store and snapshot are mode 0600. Config holds no secrets; a future Redis URL is read only from
  the environment variable named by `url_env`. Identity tokens are never stored or logged (the group cache is keyed by
  a hash).
- **Agents.** Plugin tools are opt-in per profile, re-checked on every call; writes need a reason, default to dry run
  and are audited as the agent. Approval policy lives in Hermes.

## HTTP API threat model (`/access/v1`)

See [api.md](api.md). Hermes puts no authentication in front of the plugin's routes, so each handler checks:

- **Two credentials on every route but `health`:** the portal token (`Authorization: Bearer`, compared as SHA-256
  digests in constant time; read from the Hermes secret source, never a file; absent = 503, never open) and the
  user's Cloudflare Access JWT (signature, `iss`, `aud`, expiry; identity = its email). A stolen token alone, or a
  user JWT alone, is not enough.
- **Admin AUD:** `admin/...` needs the admin application's AUD in the JWT, so a portal-only user cannot reach it even
  with the token. `me/entra-groups` changes only the caller.
- **Narrow writes:** only the listed ops are exposed (else `op_not_allowed`); changes need a reason and the current
  generation, are validated, audited as actor web, and obey ownership: the API never breaks glass.
- **Abuse limits:** body cap, per-user and failed-authentication rate limits (in memory), no detail in 500s, no
  secrets in errors or logs.
- **No CORS headers:** only the portal's backend calls it, never a browser. Keep the listener off the public internet;
  Cloudflare Access and the token are the gate, not the network.
- **Disabled users** are excluded from the snapshot and refused by `me` (403).

Not covered: a user with write access to the store or snapshot file can change decisions; protect them with file
permissions. The library does not authenticate users: the app must verify the identity token first.

## Reporting a vulnerability

Please use GitHub's private vulnerability reporting: the **Security** tab of the repository, then **Report a
vulnerability**. Do not open a public issue for a security problem. Expect an acknowledgement within a few days.

## Supported versions

Only the latest 0.x release receives security fixes. All packages are versioned together.
