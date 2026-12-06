# Ownership, users and Default roles

How the store treats who owns what, how users appear, and how roles, groups and links reach them. Everything here is
changed through the admin (CLI, plugin tools or the [HTTP API](api.md)), audited, and published in the unchanged
[snapshot v1](snapshot-v1.md).

## Ownership

Every role, policy, link and membership edge has an owner: `admin` (an operator) or `app:<name>` (made by that
app's [manifest](manifest-v2.md)); Entra sync edges are owned by `sync:entra`. Changing something another owner
manages raises `OwnershipError` (API: 409 `owned`):

| Refused | Because |
| --- | --- |
| `RemoveEntity` / `UpsertEntity` of an app role | The app owns it. |
| `RemoveMembership` of an `app:` or `sync:entra` edge | The app or the sync owns it. |
| `RemovePolicy` / adding a policy over an app policy id | The app owns it. |
| `UpsertLink` / `RemoveLink` of an app link | The app owns it. |
| `RegisterApp` claiming a role or link id owned by someone else | Ids are owned by their first owner. |

Allowed: adding or removing users and groups on app roles (those edges are `admin`-owned), `SetPolicyEnabled` on app
policies, and admin policies that name app actions (including forbids). Registering or removing app X manages the
`app:X` objects.

**Break-glass:** a change from the CLI with `--override-owner REASON` passes and the reason is audited. Web
(API) and agent actors never override.

## Provisioning and user state

The first verified visit (`GET me`) creates the `Hermes::User` (lower-case email, name, first and last seen, state
`active`) and applies the Default roles in one audited transaction (actor web, portal). Later visits only touch
`last_seen`. An `invited` user (created by `ProvisionUser`, CLI `user provision --invited`) is activated by their
first visit and gets the Default roles then.

| State | Meaning |
| --- | --- |
| `invited` | Known, not yet visited. |
| `active` | Normal. |
| `disabled` | Excluded from the snapshot (entities and `roles_index`): denied everywhere on the next check, `GET me` answers 403 `user_disabled`. Kept in the store; the portal never hard-deletes users. |

Set it with `hermes-access user state EMAIL disabled` or `SetUserState`.

## Default roles

An admin-editable list of existing roles, applied **once** when a user is provisioned. A removal afterwards sticks;
changing the list is not retroactive. `hermes-access defaults apply-all` (`ApplyDefaultRolesToAll`) adds the missing
default edges to every non-disabled user. Apps cannot set defaults.

## Entra sync

Entra groups are `Hermes::Group` entities of kind `entra`, id = the Entra object id. The portal posts the caller's
groups to `POST me/entra-groups`, or an admin posts many users to `POST admin/sync/entra`; the CLI equivalent is
`hermes-access entra sync EMAIL --group ID=NAME`. `SyncEntraGroups` upserts the groups and replaces **only that
user's** `sync:entra` user-to-group edges; edges an admin made are untouched. Mapping a group to a role is an
ordinary membership (`role assign`).

## Grants

`GrantPolicy` builds one Cedar statement from a form: `permit|forbid (principal == <uid>` for a user or
`principal in <uid>` for a group or role, `action == Hermes::Action::"<action>", resource == <uid>` or
`resource is <type>);`. The default id is `grant-<sha256(text)[:12]>`, the owner `admin`. The engine validates it
against the merged schema before it is stored. CLI: `hermes-access grant add --principal role:household --action
profile.view --profile household`.

## Landing links

A link has an id, title, URL (`http(s)://` or `/`), optional icon and description, a position and `roles`. Empty
`roles` = visible to everyone; otherwise it shows when the user's effective roles intersect. `GET me/apps` returns the
visible links. An app's launcher is an `app:<name>`-owned link whose id is the app name. Admin links:
`hermes-access link add|list|remove`.
