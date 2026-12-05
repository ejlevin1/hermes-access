# Hermes plugin

`plugin/` is a headless Hermes plugin (`plugin.yaml`, `kind: standalone`, no hooks). It registers **agent tools** so an
agent can inspect and propose access changes. It depends on `hermes-access-admin` and reads the same
[config file](config.md) as everything else. Tools are opt-in and off by default.

## Enabling it

Install the plugin directory where your Hermes install loads plugins, then list the profiles that may use the tools:

```yaml
tools:
  profiles: [assistant]
```

For a profile **not** in `tools.profiles`, nothing is registered. The list is **re-read from the config on every
call**, so removing a profile revokes its tools immediately, even in a running session: a call from a profile no
longer listed returns an error and does nothing.

On load for a listed profile the plugin syncs the Hermes inventory and republishes the snapshot when none exists or
it is behind the store. A store error disables the plugin for that profile with one log warning; `register` never
raises.

## Tools

| Tool | Kind | Purpose |
| --- | --- | --- |
| `access_show` | read | Show one user, group, role, profile, board, policy or app. |
| `access_list` | read | List entities of a kind, or all policies or apps. |
| `access_check` | read | Would a user be allowed an action on a resource (`groups` omitted = unknown). |
| `access_audit` | read | The audit log, newest first (`since`, `who`). |
| `access_impact` | read | Which decisions a list of change ops would flip, writing nothing. |
| `access_assign` | write | Make a member a child of a group or role. |
| `access_remove` | write | Remove a membership edge. |
| `access_set_attr` | write | Set an entity attribute (`unset: true` removes it). |
| `access_policy_add` | write | Add one Cedar policy statement. |
| `access_policy_enable` / `access_policy_disable` / `access_policy_remove` | write | Change a stored policy. |
| `access_app_register` | write | Register or update an app from a [manifest](manifest-v1.md). |

## Writes: `reason` and `dry_run`

Every write tool requires a non-empty `reason` (recorded in the audit log) and takes `dry_run`, which **defaults to
`true`**: the call only reports the impact and the policy-test results. The agent must pass `dry_run: false` to apply.
A write that fails a policy test is refused, exactly as in the CLI. Applied changes are audited with actor kind
`agent`, the calling profile as the name, and the Hermes session id.

## Approvals

The plugin does not decide whether an agent may call a write tool. Approvals (a human confirming a call, or
auto-approval rules) are configured in Hermes, outside this repository. The tool descriptions tell the agent that
writes need operator approval; configure Hermes so they do.

## Errors

Handlers return JSON strings: `{"ok": true, "result": ...}` or `{"ok": false, "error": "<one line>"}`. Unexpected exceptions are logged and returned as `internal error (see the Hermes log)`.
